"""
CareerMatch job recommender - standalone module (no Jupyter Notebook needed).

Quick start
-----------
    from recommender import JobRecommender
    rec = JobRecommender.load("artifacts")          # loads saved TF-IDF models / embeddings
    result = rec.recommend(resume_text, top_k=5)    # -> dict (JSON friendly)
    result["status"]           # "ok" | "partial" | "no_match"
    result["recommendations"]  # list of dicts (may be shorter than top_k, or empty)

Design notes
------------
* The ranking pipeline is: first stage (TF-IDF, embedding or hybrid RRF) -> optional
  Cross-Encoder re-ranking of the whole candidate pool -> "no suitable job" gate.
* Long texts are split into chunks using the *model tokenizer* (token budget, not word count).
* The gate (status "no_match" / "partial") uses thresholds calibrated on a validation
  split (see config.json -> no_match). It is a heuristic: the dataset only contains
  observed positive matches, so "no suitable job" is an estimate, not a proven fact.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
import unicodedata
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

import numpy as np

__version__ = "3.0.0"
METHODS = ("tfidf", "embedding", "hybrid")
DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"

DEFAULT_CONFIG = {
    "config_version": 3,
    "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
    "cross_encoder_model": "cross-encoder/ms-marco-MiniLM-L6-v2",
    "embedding_batch_size": 64,
    "chunk_overlap_tokens": 32,
    "chunk_max_chunks": 24,
    "ce_query_max_tokens": 160,
    "ce_doc_max_tokens": 340,      # 160 + 340 + 3 special tokens = 503 <= 512
    "ce_max_length": 512,
    "ce_batch_size": 32,
    "top_k": 5,
    "final_model": {"method": "tfidf", "use_cross_encoder": False,
                    "word_weight": 0.9, "rrf_k": 60, "candidate_pool": 100},
    "hybrid_experiment": {"word_weight": 1.0, "rrf_k": 10, "candidate_pool": 20},
    "no_match": {"enabled": False, "min_known_skills": 0, "query_min": 0.05, "job_min_absolute": 0.05,
                 "job_min_ratio": 0.0, "skill_min": 0.0, "unknown_skill_min": 0.10},
}

# --------------------------------------------------------------------------------------
# Text utilities
# --------------------------------------------------------------------------------------

def clean_text(value):
    from careermatch_wp1.text_preprocessing import clean_text as shared
    return shared(value)


def prepare_query(resume_text, min_words: int = 5) -> str:
    if not isinstance(resume_text, str):
        raise TypeError("resume_text must be a string.")
    query = clean_text(resume_text)
    if not query:
        raise ValueError("resume_text must not be empty.")
    if len(query.split()) < min_words:
        warnings.warn("Very short resume text; recommendations are unreliable.", stacklevel=3)
    return query


def parse_skill_list(value):
    from careermatch_wp1.skill_extraction import parse_skills
    return parse_skills(value)


def _skill_pattern(skill: str):
    return re.compile(r"(?<![\w+#-])" + re.escape(skill) + r"(?![\w+#-]|\.[A-Za-z0-9])", re.I)


_SENIOR_TITLE = re.compile(
    r"\b(director|vice president|vp|chief|head of|principal|president|c[eft]o)\b", re.I)
_JUNIOR_TITLE = re.compile(r"\b(intern|internship|junior|entry[- ]level|trainee|assistant)\b", re.I)


def stated_years_of_experience(text):
    from careermatch_wp1.resume_parser import extract_experience
    return extract_experience(text)['years']


def seniority_flag(job_title: str, years: Optional[float]) -> Optional[str]:
    """Informational only - never changes the ranking."""
    if years is None:
        return None
    if years < 3 and _SENIOR_TITLE.search(job_title or ""):
        return "title_above_stated_experience"
    if years >= 10 and _JUNIOR_TITLE.search(job_title or ""):
        return "title_below_stated_experience"
    return None


# --------------------------------------------------------------------------------------
# Input contract: ONE definition shared by evaluation and production
# --------------------------------------------------------------------------------------
# The model sees ONLY the applicant's objective/summary text and the declared skills:
#     model_query = "<objective>\nSkills: <skill 1>, <skill 2>, ..."
# Target position, education and experience never enter the model input (leakage policy of the
# D16 provenance audit). Resumes without labelled sections use a documented free-text fallback.
INPUT_CONTRACT_VERSION = 2
FREE_TEXT_SUMMARY_WORDS = 60
_HEADINGS = {
    "target_position": r"target\s+position|desired\s+position|position\s+applied\s+for",
    "objective": r"career\s+objective|objective|professional\s+summary|executive\s+summary|summary|profile",
    "skills": r"technical\s+skills|key\s+skills|core\s+competenc(?:y|ies)|skills",
    "education": r"education|academic\s+background",
    "experience": r"work\s+experience|professional\s+experience|employment\s+history|experience",
    "other": r"certifications?|projects?|languages|references|interests|awards|publications",
}
_HEADING_RES = [(name,
                 re.compile(r"(?i)(?<![\w-])(?:%s)\s*:" % pat),
                 re.compile(r"(?im)^[ \t]*(?:%s)[ \t]*$" % pat)) for name, pat in _HEADINGS.items()]
_TOKEN_RE = re.compile(r"[a-z0-9+#.]+(?:[-/][a-z0-9+#.]+)*")


def split_resume_sections(text):
    from careermatch_wp1.skill_extraction import split_sections
    return split_sections(text)


def skills_from_section(section):
    return sorted({normalize_skill(s) for s in re.split(r'[,;|\n•]+', section or '') if s.strip()})


def build_model_query(objective,skills):
    from wp1_adapter import build_query
    return build_query(skills)


def extract_vocabulary_skills(text, vocabulary, max_ngram=4, limit=80):
    from careermatch_wp1.skill_extraction import extract_resume_skills
    return [s for s in extract_resume_skills(text) if s in vocabulary][:limit]


def standardize_resume(resume_text,skill_vocabulary=None):
    from wp1_adapter import standardize_resume as shared
    return shared(resume_text,skill_vocabulary)


# --------------------------------------------------------------------------------------
# Artifact integrity (hashes of every saved file + job order + settings)
# --------------------------------------------------------------------------------------
MANIFEST_NAME = "artifact_manifest.json"


class ArtifactIntegrityError(RuntimeError):
    """Saved models / matrices do not match their manifest (edited, rebuilt or from another dataset)."""


def _file_digest(path) -> dict:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return {"sha256": digest.hexdigest(), "bytes": int(Path(path).stat().st_size)}


# --------------------------------------------------------------------------------------
# Token-based chunking / truncation (uses the model's own *fast* tokenizer)
# --------------------------------------------------------------------------------------

def _tokenize_with_offsets(text: str, tokenizer):
    try:
        enc = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
    except NotImplementedError as exc:  # slow tokenizers have no offsets
        raise RuntimeError("A *fast* tokenizer is required for token-based chunking.") from exc
    ids = list(enc["input_ids"])
    offsets = [tuple(o) for o in enc["offset_mapping"]]
    try:
        words = list(enc.word_ids())
    except Exception:  # no word ids -> cannot snap to word boundaries
        words = None
    return ids, offsets, words


def _word_starts(words, n):
    if words is None:
        return [True] * (n + 1)
    starts = [True] * (n + 1)          # index n (end of text) is always a boundary
    for i in range(1, n):
        starts[i] = words[i] is None or words[i] != words[i - 1]
    return starts


def count_tokens(text: str, tokenizer, add_special_tokens: bool = True) -> int:
    return len(tokenizer(text, add_special_tokens=add_special_tokens)["input_ids"])


def chunk_by_tokens(text: str, tokenizer, max_tokens: int, overlap: int = 0,
                    max_chunks: Optional[int] = None, return_info: bool = False):
    """Split `text` into overlapping chunks of at most `max_tokens` *tokens*.

    Chunk boundaries are snapped to word boundaries, and the chunk text is sliced from the
    original string (via offsets), so re-tokenising a chunk gives the same tokens.
    `max_tokens` must leave room for special tokens (use model.max_seq_length - 2).
    """
    if max_tokens < 8:
        raise ValueError("max_tokens is too small")
    overlap = max(0, min(int(overlap), max_tokens // 2))
    ids, offs, words = _tokenize_with_offsets(text, tokenizer)
    n = len(ids)
    if n <= max_tokens:
        return ([text], [n], False) if return_info else [text]
    starts = _word_starts(words, n)
    chunks, lengths, truncated, s = [], [], False, 0
    while True:
        e = min(s + max_tokens, n)
        if e < n:
            e2 = e
            while e2 > s and not starts[e2]:
                e2 -= 1
            if e2 > s:
                e = e2
        chunks.append(text[offs[s][0]:offs[e - 1][1]])
        lengths.append(e - s)
        if e >= n:
            break
        if max_chunks is not None and len(chunks) >= max_chunks:
            truncated = True
            break
        nxt = e - overlap
        while nxt < n and not starts[nxt]:
            nxt += 1
        s = nxt if nxt > s else e
    return (chunks, lengths, truncated) if return_info else chunks


def truncate_by_tokens(text: str, tokenizer, max_tokens: int) -> str:
    """Keep the first `max_tokens` tokens of `text` (cut on a word boundary)."""
    ids, offs, words = _tokenize_with_offsets(text, tokenizer)
    n = len(ids)
    if n <= max_tokens:
        return text
    starts = _word_starts(words, n)
    e = max_tokens
    e2 = e
    while e2 > 0 and not starts[e2]:
        e2 -= 1
    if e2 > 0:
        e = e2
    return text[:offs[e - 1][1]]


# --------------------------------------------------------------------------------------
# Ranking helpers (shared by single queries and batch evaluation)
# --------------------------------------------------------------------------------------

def reciprocal_rank_fusion(rank_lists, k: int = 60) -> dict:
    """Standard RRF over explicit ranked lists; an item missing from a list gets 0 from it."""
    fused = {}
    for ranked in rank_lists:
        for position, item in enumerate(ranked, start=1):
            fused[item] = fused.get(item, 0.0) + 1.0 / (k + position)
    return fused


def rank_matrix(scores: np.ndarray) -> np.ndarray:
    """1-based rank of every job in every row (ties broken by job index, deterministic)."""
    scores = np.atleast_2d(scores)
    order = np.argsort(-scores, axis=1, kind="stable")
    ranks = np.empty_like(order)
    rows = np.arange(scores.shape[0])[:, None]
    ranks[rows, order] = np.arange(1, scores.shape[1] + 1)[None, :]
    return ranks


def rrf_matrix(rank_a: np.ndarray, rank_b: np.ndarray, pool: int, k: int) -> np.ndarray:
    """Vectorised RRF: only the top-`pool` of each list contributes (standard RRF)."""
    fused = np.where(rank_a <= pool, 1.0 / (k + rank_a), 0.0)
    fused += np.where(rank_b <= pool, 1.0 / (k + rank_b), 0.0)
    return fused


def first_stage(S_tf, S_em, method: str, pool: int, rrf_k: int):
    """Return (order, base): order = top-`pool` job indices per row, base = score matrix used."""
    if method == "tfidf":
        base = S_tf
    elif method == "embedding":
        base = S_em
    elif method == "hybrid":
        base = rrf_matrix(rank_matrix(S_tf), rank_matrix(S_em), pool, rrf_k)
    else:
        raise ValueError(f"method must be one of {METHODS}")
    order = np.argsort(-base, axis=1, kind="stable")[:, :pool]
    return order, base


# --------------------------------------------------------------------------------------
# Model loading (offline-first, because the machine may not reach the HF hub)
# --------------------------------------------------------------------------------------

def load_sentence_model(name):
    path=Path(name)
    if not path.is_dir():raise FileNotFoundError('Local SentenceTransformer weights missing; run explicit reconstruction preparation, never inference downloads')
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:raise RuntimeError('Semantic scoring requires optional neural dependencies: pip install .[neural]') from exc
    return SentenceTransformer(str(path),local_files_only=True,device='cpu')


def load_cross_encoder_model(name,max_length=512):
    if not Path(name).is_dir():raise FileNotFoundError('Local Cross-Encoder weights missing; online fallback is disabled')
    try:
        from sentence_transformers import CrossEncoder
    except ImportError as exc:raise RuntimeError('Cross-Encoder requires optional neural dependencies') from exc
    return CrossEncoder(str(name),max_length=max_length,local_files_only=True,device='cpu')


def get_tokenizer(model,model_name):
    if getattr(model,'tokenizer',None) is None:raise RuntimeError('Loaded local model has no tokenizer')
    return model.tokenizer


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def jobs_fingerprint(jobs) -> dict:
    return {"job_ids_sha256": _sha256("\n".join(jobs.job_id.astype(str))),
            "job_text_sha256": _sha256("\x1f".join(jobs.job_document.astype(str)))}


def _jsonable(x):
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    return x


# --------------------------------------------------------------------------------------
# The recommender
# --------------------------------------------------------------------------------------

GENERAL_SKILLS = {
    "communication",
    "teamwork",
    "leadership",
    "problem solving",
    "time management",
    "project management",
    "microsoft office",
    "microsoft excel",
    "excel",
    "word",
    "powerpoint",
    "organization",
    "adaptability",
    "critical thinking",
    "interpersonal skills",
    "multitasking"
}


# 2. Normalize skill names

def normalize_skill(skill):
    from careermatch_wp1.skill_extraction import normalize_skill as shared
    return shared(skill)


# 3. Calculate weighted skill matching

def calculate_skill_match(matched_skills, job_skills):

    matched = {
        normalize_skill(s)
        for s in matched_skills
        if str(s).strip()
    }

    required = {
        normalize_skill(s)
        for s in job_skills
        if str(s).strip()
    }

    if not required:
        return np.nan

    weights = {
        skill: 0.25 if skill in GENERAL_SKILLS else 1.0
        for skill in required
    }

    matched_weight = sum(
        weights[skill]
        for skill in required & matched
    )

    total_weight = sum(weights.values())

    return float(matched_weight / total_weight)


def known_skill_count(model_query, vocabulary) -> int:
    """Domain evidence for the no-match gate: how many distinct NON-generic skills of the resume exist in the
    job-skill vocabulary. Works on the standardised model query ("<objective>\nSkills: a, b, c")."""
    _, _, tail = str(model_query).rpartition("Skills:")
    found = set()
    for item in re.split(r"[,;|\n\u2022]+", tail):
        skill = re.sub(r"\s+", " ", item.strip()).casefold()
        if skill and skill in vocabulary and skill not in GENERAL_SKILLS:
            found.add(skill)
    return len(found)


# 4. Shared No-Match filtering function

def apply_no_match_filter(
    similarity_scores,
    skill_match_scores,
    config,
    best_score=None,
    domain_skills=None
):

    similarities = np.asarray(
        similarity_scores,
        dtype=float
    )

    skills = np.asarray(
        skill_match_scores,
        dtype=float
    )

    if similarities.ndim != 1:
        raise ValueError("Scores must be one-dimensional.")

    if similarities.shape != skills.shape:
        raise ValueError("Score arrays must have the same shape.")

    if similarities.size == 0:
        return np.array([], dtype=bool), "no_candidates"

    if not np.isfinite(similarities).all():
        raise ValueError("Invalid similarity scores.")

    if np.isinf(skills).any():
        raise ValueError("Invalid skill matching scores.")

    known_skills = np.isfinite(skills)

    if ((skills[known_skills] < 0) |
        (skills[known_skills] > 1)).any():
        raise ValueError("Skill scores must be between 0 and 1.")

    if not config.get("enabled", True):
        return np.ones(len(similarities), dtype=bool), None

    if best_score is None:
        best_score = float(similarities.max())

    if not np.isfinite(best_score):
        raise ValueError("Invalid best similarity score.")

    # Query-level filtering

    if best_score <= 0 or best_score < config["query_min"]:
        return (
            np.zeros(len(similarities), dtype=bool),
            "low_lexical_similarity"
        )

    # Domain evidence: the resume must declare enough non-generic skills that exist in the job corpus
    min_known = int(config.get("min_known_skills", 0) or 0)
    if min_known > 0 and domain_skills is not None and domain_skills < min_known:
        return np.zeros(len(similarities), dtype=bool), "insufficient_domain_skills"

    # Absolute similarity filtering

    absolute_mask = (
        similarities >= config["job_min_absolute"]
    )

    # Relative similarity filtering

    relative_mask = (
        similarities >=
        best_score * config["job_min_ratio"]
    )

    # Weighted skill filtering

    skill_mask = np.where(
        known_skills,
        skills >= config["skill_min"],
        similarities >= config["unknown_skill_min"]
    )

    # Combine all filtering conditions

    keep = (
        absolute_mask
        & relative_mask
        & skill_mask
    )

    if not keep.any():
        return keep, "no_eligible_jobs"

    return keep, None



class JobRecommender:
    FILES = {"jobs": "jobs.csv", "word": "tfidf_word.joblib", "char": "tfidf_char.joblib",
             "Xw": "tfidf_jobs_word.npz", "Xc": "tfidf_jobs_char.npz",
             "emb": "job_embeddings.npy", "emb_meta": "job_embeddings_meta.json",
             "ids_tfidf": "job_tfidf_ids.json", "ids_emb": "job_embedding_ids.json",
             "config": "config.json"}

    def __init__(self, jobs, tfidf_word, tfidf_char, X_word, X_char,
                 job_embeddings=None, config=None, artifacts_dir=None):
        if len(jobs) == 0:
            raise ValueError("Job catalog is empty.")
        self.jobs = jobs.reset_index(drop=True)
        self.tfidf_word, self.tfidf_char = tfidf_word, tfidf_char
        self.X_word, self.X_char = X_word, X_char
        self.job_embeddings = job_embeddings
        if config and ("tfidf_query_min" in config.get("no_match", {}) or "embedding_query_min" in config.get("no_match", {})):
            raise ValueError("Legacy no-match config: rebuild artifacts and rerun validation calibration.")
        self.config = _merge(DEFAULT_CONFIG, config or {})
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else None
        self.job_ids = self.jobs.job_id.astype(str).to_numpy()
        self._skill_lists = [parse_skill_list(s) for s in self.jobs.get("skills_json", [[]] * len(self.jobs))]
        self._skill_patterns = {}
        self._vocab = None
        self.dataset_info = None
        self._st = self._ce = self._emb_tok = self._ce_tok = self._ce_docs_cache = None

    # ----- input contract ---------------------------------------------------------------
    @property
    def skill_vocabulary(self):
        if self._vocab is None:
            self._vocab = {s for lst in self._skill_lists for s in lst}
        return self._vocab

    def standardize(self, resume_text) -> dict:
        return standardize_resume(resume_text, self.skill_vocabulary)

    # ----- integrity manifest -----------------------------------------------------------
    _HASHED = ("jobs", "word", "char", "Xw", "Xc", "emb", "emb_meta", "ids_tfidf", "ids_emb", "config")

    def model_settings(self) -> dict:
        c = self.config
        keys = ("embedding_model", "cross_encoder_model", "embedding_batch_size", "chunk_overlap_tokens",
                "chunk_max_chunks", "ce_query_max_tokens", "ce_doc_max_tokens", "ce_max_length",
                "ce_batch_size", "top_k", "final_model", "no_match", "hybrid_experiment")
        tfidf = {}
        for name, vec, X in (("word", self.tfidf_word, self.X_word), ("char", self.tfidf_char, self.X_char)):
            p = vec.get_params()
            tfidf[name] = {"analyzer": p["analyzer"], "ngram_range": list(p["ngram_range"]),
                           "min_df": p["min_df"], "max_features": p["max_features"],
                           "sublinear_tf": p["sublinear_tf"], "vocabulary_size": int(len(vec.vocabulary_)),
                           "matrix_shape": [int(X.shape[0]), int(X.shape[1])]}
        return {**{k: c.get(k) for k in keys}, "tfidf": tfidf, "input_contract_version": INPUT_CONTRACT_VERSION}

    def write_manifest(self):
        if self.artifacts_dir is None:
            return None
        d = self.artifacts_dir
        self.write_id_files()
        path = d / MANIFEST_NAME
        old = {}
        if path.exists():
            try:
                old = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                old = {}
        settings = self.model_settings()
        manifest = {
            "manifest_version": 1, "package_version": __version__,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "files": self._manifest_files(d),
            "jobs": {"n_jobs": int(len(self.jobs)), **jobs_fingerprint(self.jobs)},
            "model_settings": settings,
            "model_settings_sha256": _sha256(json.dumps(settings, sort_keys=True, ensure_ascii=False)),
            "dataset": self.dataset_info if self.dataset_info is not None else old.get("dataset"),
        }
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return manifest

    @staticmethod
    def verify_files(artifacts_dir) -> dict:
        d = Path(artifacts_dir)
        manifest_path = d / MANIFEST_NAME
        if not manifest_path.exists():
            raise ArtifactIntegrityError(f"{MANIFEST_NAME} is missing in {d}; rebuild the artifacts.")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        mandatory={JobRecommender.FILES[k] for k in ('jobs','word','char','Xw','Xc','config','ids_tfidf')}
        if not mandatory.issubset(manifest.get('files',{})):
            raise ArtifactIntegrityError('Manifest omits mandatory core files')
        problems = []
        for name, info in manifest["files"].items():
            p = d / name
            if not p.exists():
                problems.append(f"{name}: missing")
            elif _file_digest(p)["sha256"] != info["sha256"]:
                problems.append(f"{name}: content changed")
        if problems:
            raise ArtifactIntegrityError("Artifact files do not match the manifest -> " + "; ".join(problems))
        return manifest

    def verify_loaded(self, manifest) -> None:
        problems = []
        for matrix,vectorizer in ((self.X_word,self.tfidf_word),(self.X_char,self.tfidf_char)):
            if matrix.shape != (len(self.jobs),len(vectorizer.vocabulary_)) or not np.isfinite(matrix.data).all():
                problems.append('Sparse matrix shape or finite-value invariant failed')
        for key, value in {"n_jobs": int(len(self.jobs)), **jobs_fingerprint(self.jobs)}.items():
            if manifest["jobs"].get(key) != value:
                problems.append(f"jobs.{key} differs (job order or job text changed)")
        current = _sha256(json.dumps(self.model_settings(), sort_keys=True, ensure_ascii=False))
        if current != manifest["model_settings_sha256"]:
            problems.append("model settings (config.json, TF-IDF parameters or matrix shapes) differ from the manifest")
        if not problems:
            self.verify_id_files()
        if problems:
            raise ArtifactIntegrityError("Loaded artifacts are inconsistent -> " + "; ".join(problems))

    # ----- lazily loaded neural models --------------------------------------------------
    @property
    def embedding_model(self):
        if self._st is None:
            self._st = load_sentence_model(self._model_ref("embedding_model", "embedding"))
        return self._st

    @property
    def embedding_tokenizer(self):
        if self._emb_tok is None:
            self._emb_tok = get_tokenizer(self.embedding_model, self.config["embedding_model"])
        return self._emb_tok

    @property
    def cross_encoder(self):
        if self._ce is None:
            self._ce = load_cross_encoder_model(self._model_ref("cross_encoder_model", "cross_encoder"),
                                                self.config["ce_max_length"])
        return self._ce

    @property
    def cross_encoder_tokenizer(self):
        if self._ce_tok is None:
            self._ce_tok = get_tokenizer(self.cross_encoder, self.config["cross_encoder_model"])
        return self._ce_tok

    @property
    def embeddings_ready(self) -> bool:
        return self.job_embeddings is not None

    @property
    def available_methods(self):
        return METHODS if self.embeddings_ready else ("tfidf",)

    # ----- building / loading artifacts -------------------------------------------------
    @staticmethod
    def make_jobs_table(job_df):
            from wp1_adapter import job_catalog
            if 'job_description_processed' in job_df:return job_catalog(job_df)
            jobs=job_df.copy()
            if jobs.job_id.isna().any() or not jobs.job_id.astype(str).str.strip().ne('').all() or not jobs.job_id.is_unique:raise ValueError('Invalid job IDs')
            jobs['job_document']=jobs.job_description.map(clean_text)
            jobs['skills_json']=jobs.clean_skills.map(lambda x:json.dumps(parse_skill_list(x))) if 'clean_skills' in jobs else '[]'
            return jobs[['job_id','job_title','category','job_document','skills_json']].reset_index(drop=True)

    @classmethod
    def build(cls, jobs, artifacts_dir, config=None, build_embeddings=True, force_embeddings=False,
              dataset_manifest=None):
        """Fit TF-IDF on the job texts, (optionally) embed them, and save everything."""
        import joblib
        from scipy.sparse import save_npz
        from sklearn.feature_extraction.text import TfidfVectorizer
        artifacts_dir = Path(artifacts_dir)
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        tf_word = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=250_000, sublinear_tf=True,
                                  strip_accents="unicode", token_pattern=r"(?u)\b[\w+#.-]{2,}\b")
        tf_char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3,
                                  max_features=150_000, sublinear_tf=True)
        Xw = tf_word.fit_transform(jobs.job_document)
        Xc = tf_char.fit_transform(jobs.job_document)
        joblib.dump(tf_word, artifacts_dir / cls.FILES["word"])
        joblib.dump(tf_char, artifacts_dir / cls.FILES["char"])
        save_npz(artifacts_dir / cls.FILES["Xw"], Xw)
        save_npz(artifacts_dir / cls.FILES["Xc"], Xc)
        jobs.to_csv(artifacts_dir / cls.FILES["jobs"], index=False, encoding="utf-8")
        rec = cls(jobs, tf_word, tf_char, Xw, Xc, None, config, artifacts_dir)
        rec.dataset_info = dataset_manifest
        if build_embeddings:
            rec.build_embeddings(force=force_embeddings)
        rec.save_config()
        return rec

    @classmethod
    def load(cls, artifacts_dir=None, load_embeddings=True, verify=True):
        import joblib
        import pandas as pd
        from scipy.sparse import load_npz
        d = Path(artifacts_dir or DEFAULT_ARTIFACTS_DIR)
        if not (d / cls.FILES["config"]).exists():
            raise FileNotFoundError(f"No artifacts found in {d.resolve()} (run the notebook export cell first).")
        manifest = cls.verify_files(d) if verify else None      # hashes are checked BEFORE joblib unpickles anything
        config = json.loads((d / cls.FILES["config"]).read_text(encoding="utf-8"))
        jobs = pd.read_csv(d / cls.FILES["jobs"], dtype={"job_id": str}, keep_default_na=False)
        _check_library_versions(config)
        rec = cls(jobs, joblib.load(d / cls.FILES["word"]), joblib.load(d / cls.FILES["char"]),
                  load_npz(d / cls.FILES["Xw"]).tocsr(), load_npz(d / cls.FILES["Xc"]).tocsr(),
                  None, config, d)
        if verify:
            rec.verify_loaded(manifest)
            rec.dataset_info = manifest.get("dataset")
        if load_embeddings and (d / cls.FILES["emb"]).exists() and (d / cls.FILES["emb_meta"]).exists():
            meta = json.loads((d / cls.FILES["emb_meta"]).read_text(encoding="utf-8"))
            emb = np.load(d / cls.FILES["emb"])
            bad = [k for k, v in jobs_fingerprint(rec.jobs).items() if meta.get(k) != v]
            if bad or emb.ndim!=2 or emb.shape != (len(rec.jobs),meta.get('embedding_dim')) or not np.isfinite(emb).all():
                raise ArtifactIntegrityError(f"Saved embeddings do not match verified dimensions and job identity ({bad})")
            else:
                rec.job_embeddings = emb
        return rec

    def save_config(self):
        if self.artifacts_dir is None:
            raise RuntimeError("artifacts_dir is not set")
        import sklearn
        cfg = dict(self.config)
        cfg["library_versions"] = {"scikit-learn": sklearn.__version__, "numpy": np.__version__}
        (self.artifacts_dir / self.FILES["config"]).write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        self.write_manifest()

    # ----- embeddings -------------------------------------------------------------------
    @property
    def max_chunk_tokens(self) -> int:
        return int(self.embedding_model.max_seq_length) - 2      # [CLS] and [SEP]

    def chunk_for_embedding(self, text, return_info=False):
        return chunk_by_tokens(text, self.embedding_tokenizer, self.max_chunk_tokens,
                               self.config["chunk_overlap_tokens"], self.config["chunk_max_chunks"],
                               return_info=return_info)

    def encode_documents(self, texts, show_progress=False):
        """Chunk by tokens -> embed chunks -> token-weighted mean -> L2 normalise."""
        chunks, owners, weights = [], [], []
        for i, text in enumerate(texts):
            cs, lens, _ = self.chunk_for_embedding(text, return_info=True)
            chunks += cs
            owners += [i] * len(cs)
            weights += lens
        vecs = self.embedding_model.encode(
            chunks, batch_size=self.config["embedding_batch_size"], show_progress_bar=show_progress,
            convert_to_numpy=True, normalize_embeddings=True).astype("float32")
        out = np.zeros((len(texts), vecs.shape[1]), dtype="float32")
        np.add.at(out, np.asarray(owners), vecs * np.asarray(weights, dtype="float32")[:, None])
        out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
        return out

    def embedding_signature(self):
        try:
            import sentence_transformers
            st_version = sentence_transformers.__version__
        except Exception:
            st_version = None
        local = self.artifacts_dir / 'models' / 'embedding' if self.artifacts_dir else None
        local_files = {p.relative_to(local).as_posix(): _file_digest(p)['sha256'] for p in sorted(local.rglob('*')) if p.is_file() and '.cache' not in p.parts} if local and local.is_dir() else {'in_memory_model': type(self.embedding_model).__name__}
        return {"cache_version": 4, "model_name": self.config["embedding_model"], "local_model_fingerprints": local_files,
                "sentence_transformers_version": st_version,
                "max_seq_length": int(self.embedding_model.max_seq_length),
                "chunking": "tokens", "pooling": "token_weighted_mean",
                "chunk_overlap_tokens": self.config["chunk_overlap_tokens"],
                "chunk_max_chunks": self.config["chunk_max_chunks"],
                "n_jobs": int(len(self.jobs)), **jobs_fingerprint(self.jobs)}

    def build_embeddings(self, force=False, verbose=True):
        if self.artifacts_dir is None:
            raise RuntimeError("artifacts_dir is not set")
        path, meta_path = self.artifacts_dir / self.FILES["emb"], self.artifacts_dir / self.FILES["emb_meta"]
        sig = self.embedding_signature()
        reason = "force_rebuild" if force else None
        if reason is None and not (path.exists() and meta_path.exists()):
            reason = "cache_missing"
        if reason is None:
            try:
                saved = json.loads(meta_path.read_text(encoding="utf-8"))
                cached = np.load(path)
            except Exception as exc:
                reason = f"cache_unreadable: {type(exc).__name__}"
            else:
                bad = [k for k in sig if saved.get(k) != sig[k]]
                if bad:
                    reason = "metadata_mismatch: " + ", ".join(bad)
                elif cached.shape != (len(self.jobs), saved.get("embedding_dim")):
                    reason = f"shape_mismatch: {cached.shape}"
                elif not np.isfinite(cached).all():
                    reason = "non_finite_values"
        if reason is None:
            if verbose:
                print("Embedding cache is valid:", cached.shape)
            self.job_embeddings = cached
            self.write_manifest()
            return cached
        if verbose:
            print("Building job embeddings. Reason:", reason)
        fresh = self.encode_documents(self.jobs.job_document.tolist(), show_progress=True)
        np.save(path, fresh)
        meta_path.write_text(json.dumps({**sig, "embedding_dim": int(fresh.shape[1])}), encoding="utf-8")
        self.job_embeddings = fresh
        self.write_manifest()
        return fresh

    # ----- scoring ----------------------------------------------------------------------
    def tfidf_components(self, queries):
        """(word_cosine, char_cosine) matrices, shape (n_queries, n_jobs). Vectors are L2-normalised."""
        qw, qc = self.tfidf_word.transform(queries), self.tfidf_char.transform(queries)
        return (np.asarray((qw @ self.X_word.T).todense(), dtype="float64"),
                np.asarray((qc @ self.X_char.T).todense(), dtype="float64"))

    def tfidf_scores(self, queries, word_weight=None):
        w = self.config["final_model"]["word_weight"] if word_weight is None else word_weight
        S_w, S_c = self.tfidf_components(queries)
        return w * S_w + (1.0 - w) * S_c

    def embedding_scores(self, queries):
        if not self.embeddings_ready:
            raise RuntimeError("Job embeddings are not available; cannot use embedding / hybrid methods.")
        return np.asarray(self.encode_documents(list(queries)) @ self.job_embeddings.T, dtype="float64")

    def _ce_docs(self):
        if self._ce_docs_cache is None:
            tok, limit = self.cross_encoder_tokenizer, self.config["ce_doc_max_tokens"]
            self._ce_docs_cache = [truncate_by_tokens(d, tok, limit) for d in self.jobs.job_document]
        return self._ce_docs_cache

    def cross_encoder_scores(self, query, job_indices):
        return self.cross_encoder_scores_batch([query], [job_indices])[0]

    def cross_encoder_scores_batch(self, queries, job_index_lists, show_progress=False):
        """Score every (query, job) pair in the given pools; texts are cut by *tokens*."""
        qtok, qlimit = self.cross_encoder_tokenizer, self.config["ce_query_max_tokens"]
        docs, pairs, sizes = self._ce_docs(), [], []
        for q, idxs in zip(queries, job_index_lists):
            qq = truncate_by_tokens(q, qtok, qlimit)
            pairs += [[qq, docs[i]] for i in idxs]
            sizes.append(len(idxs))
        flat = np.asarray(self.cross_encoder.predict(
            pairs, batch_size=self.config["ce_batch_size"], show_progress_bar=show_progress),
            dtype="float64").reshape(-1)
        return np.split(flat, np.cumsum(sizes)[:-1])

    # ----- public API -------------------------------------------------------------------
    def matched_skills(self,text_lower,job_idx):
        from careermatch_wp1.skill_extraction import extract_resume_skills
        cache=getattr(self,'_query_skill_cache',None)
        if cache is None:self._query_skill_cache={};cache=self._query_skill_cache
        if text_lower not in cache:
            items={normalize_skill(s).removeprefix('skills:').strip() for s in re.split(r'[,;\n]+',text_lower) if s.strip()}
            items={s for s in items if not re.match(r'^(?:no|not|without|never|lack)\b',s)}
            if len(cache)>=128:cache.clear()
            cache[text_lower]=items|set(extract_resume_skills(text_lower))
        return sorted(cache[text_lower] & set(self._skill_lists[job_idx]))

    def candidate_skill_scores(self, query, indices):
        return np.asarray([calculate_skill_match(
            self.matched_skills(query.casefold(), int(j)), self._skill_lists[int(j)])
            for j in indices], dtype=float)

    def rank_candidates(self, query, S_tf, S_em, method, pool, rrf_k, use_ce):
        order, base = first_stage(S_tf, S_em, method, pool, rrf_k)
        pool_idx = order[0]
        if use_ce:
            ce = self.cross_encoder_scores(query, pool_idx)
            reorder = np.lexsort((np.arange(len(pool_idx)), -ce))
            return pool_idx, pool_idx[reorder], ce[reorder], base, ce
        return pool_idx, pool_idx, base[0][pool_idx], base, None

    # ----- scores of ALL jobs (for evaluation / the evaluation teammate) ------------------
    def _prepared_queries(self,texts,standardize):
            if isinstance(texts,str):texts=[texts]
            texts=list(texts)
            return [self.standardize(prepare_query(t))['model_query'] if standardize else (clean_text(t) if isinstance(t,str) else prepare_query(t)) for t in texts]

    def score_matrix(self,texts,method=None,word_weight=None,rrf_k=None,standardize=True):
            method=method or self.config['final_model']['method']
            if method not in METHODS:raise ValueError(f'method must be one of {METHODS}')
            components=self.score_components(texts,rrf_k,word_weight,standardize,include_semantic=method!='tfidf')
            return components[{'tfidf':'tfidf','embedding':'semantic','hybrid':'hybrid'}[method]]

    def score_components(self,texts,rrf_k=None,word_weight=None,standardize=True,include_semantic=False):
            queries=self._prepared_queries(texts,standardize)
            tf=self.tfidf_scores(queries,word_weight)
            if not include_semantic:return {'tfidf':tf,'semantic':None,'hybrid':None,'hybrid_full_catalog_rrf':None,'availability':{'tfidf':True,'semantic':False,'hybrid':False}}
            if not self.embeddings_ready:raise RuntimeError('Semantic scoring requested but verified job embeddings unavailable')
            em=self.embedding_scores(queries)
            cfg=self.config.get('hybrid_experiment',{'word_weight':1.,'rrf_k':10,'candidate_pool':20})
            hybrid_tf=self.tfidf_scores(queries,cfg['word_weight'])
            hybrid=rrf_matrix(rank_matrix(hybrid_tf),rank_matrix(em),cfg['candidate_pool'],cfg['rrf_k'])
            full=rrf_matrix(rank_matrix(tf),rank_matrix(em),len(self.jobs),int(rrf_k or 60))
            return {'tfidf':tf,'semantic':em,'hybrid':hybrid,'hybrid_full_catalog_rrf':full,'availability':{'tfidf':True,'semantic':True,'hybrid':True}}

    def score_jobs(self,resume_text,method=None,word_weight=None,rrf_k=None,standardize=True,include_semantic=False):
            prepare_query(resume_text)
            method=method or self.config['final_model']['method']
            if method not in METHODS:raise ValueError(f'method must be one of {METHODS}')
            if method!='tfidf' and not include_semantic:raise ValueError('Neural ranking requires include_semantic=True')
            std=self.standardize(resume_text) if standardize else None
            query=std['model_query'] if std else clean_text(resume_text)
            comps=self.score_components([query],rrf_k,word_weight,False,include_semantic)
            n=len(self.jobs);nan=np.full(n,np.nan);tf=comps['tfidf'][0];em=comps['semantic'][0] if comps['semantic'] is not None else nan;hy=comps['hybrid'][0] if comps['hybrid'] is not None else nan
            full=comps['hybrid_full_catalog_rrf'][0] if comps['hybrid_full_catalog_rrf'] is not None else nan
            score={'tfidf':tf,'embedding':em,'hybrid':hy}[method];order=np.argsort(-score,kind='stable')
            matched=[self.matched_skills(query.casefold(),int(j)) for j in order]
            df=pd.DataFrame({'job_id':self.job_ids[order],'job_index':order,'job_title':self.jobs.job_title.to_numpy()[order],'category':self.jobs.category.to_numpy()[order],
                'rank':np.arange(1,n+1),'score':score[order],'method':method,'tfidf_score':tf[order],'semantic_score':em[order],'hybrid_score':hy[order],
                'hybrid_tuned_pool_rrf_score':hy[order],'hybrid_full_catalog_rrf_score':full[order],'tfidf_rank':rank_matrix(tf)[0][order],
                'semantic_rank':rank_matrix(em)[0][order] if include_semantic else [None]*n,'matched_skills':matched,'n_matched_skills':list(map(len,matched)),
                'semantic_available':include_semantic,'hybrid_available':include_semantic})
            df.attrs.update(model_query=query,input_format=std['input_format'] if std else 'trusted_preprocessed',method=method,n_jobs=n,components_available=comps['availability'],
                domain_skills_recognised=known_skill_count(query,self.skill_vocabulary),hybrid_experiment=self.config.get('hybrid_experiment'),full_catalog_rrf={'word_weight':self.config['final_model']['word_weight'],'k':60,'pool':n},model_version=__version__)
            return df

    def score_resumes_for_job(self, job_id, texts, method=None, word_weight=None, rrf_k=None, standardize=True):
        """The other direction: one job -> scores of many resumes (columns: resume_index, score, rank)."""
        hits = np.flatnonzero(np.asarray(self.job_ids).astype(str) == str(job_id))
        if not len(hits):
            raise KeyError(f"unknown job_id {job_id!r}")
        scores = self.score_matrix(texts, method, word_weight, rrf_k, standardize)[:, int(hits[0])]
        order = np.lexsort((np.arange(len(scores)), -scores))
        rank = np.empty(len(scores), dtype=int)
        rank[order] = np.arange(1, len(scores) + 1)
        return pd.DataFrame({"resume_index": np.arange(len(scores)), "score": scores, "rank": rank})

    # ----- offline use of the neural models ---------------------------------------------
    def _model_ref(self,key,folder):
            local=self.artifacts_dir/'models'/folder if self.artifacts_dir is not None else None
            if local is None or not local.is_dir():raise FileNotFoundError(f'Bundled local {folder} model missing')
            return str(local)

    def save_neural_models(self, embedding=True, cross_encoder=True):
        """Reserialize already prepared local models and refresh integrity metadata.

        Explicit online preparation is provided by scripts/download_models.py.
        This compatibility helper never resolves a Hub model identifier.
        """
        base = self.artifacts_dir / "models"
        if embedding:
            load_sentence_model(str(base / "embedding")).save(str(base / "embedding"))
        if cross_encoder:
            load_cross_encoder_model(str(base / "cross_encoder"), self.config["ce_max_length"]).save(str(base / "cross_encoder"))
        self._st = self._ce = self._emb_tok = self._ce_tok = None
        self.write_manifest()

    def _manifest_files(self, d):
        files = {self.FILES[k]: _file_digest(d / self.FILES[k]) for k in self._HASHED if (d / self.FILES[k]).exists()}
        models = d / "models"
        if models.is_dir():
            for p in sorted(models.rglob("*")):
                if p.is_file() and '.cache' not in p.parts:
                    files[p.relative_to(d).as_posix()] = _file_digest(p)
        return files

    def write_id_files(self):
        """job_tfidf_ids.json / job_embedding_ids.json: the job id of EVERY matrix row, in matrix order."""
        if self.artifacts_dir is None:
            return
        ids = [str(i) for i in self.job_ids]
        base = {"row_order": "row i of the matrix == job_ids[i] == row i of jobs.csv", "n_rows": len(ids),
                "ids_sha256": _sha256("\n".join(ids)), "job_ids": ids}
        (self.artifacts_dir / self.FILES["ids_tfidf"]).write_text(json.dumps(
            {**base, "matrices": [self.FILES["Xw"], self.FILES["Xc"]],
             "matrix_shapes": [list(self.X_word.shape), list(self.X_char.shape)]}, ensure_ascii=False), encoding="utf-8")
        if self.job_embeddings is not None:
            (self.artifacts_dir / self.FILES["ids_emb"]).write_text(json.dumps(
                {**base, "matrices": [self.FILES["emb"]], "matrix_shapes": [list(self.job_embeddings.shape)]},
                ensure_ascii=False), encoding="utf-8")

    def verify_id_files(self):
        """The id files must match jobs.csv order and the real matrix shapes (raises ArtifactIntegrityError)."""
        d, problems = self.artifacts_dir, []
        ids = [str(i) for i in self.job_ids]
        for key, rows in (("ids_tfidf", [self.X_word.shape[0], self.X_char.shape[0]]), ("ids_emb", None)):
            path = d / self.FILES[key]
            if not path.exists():
                if key == "ids_tfidf":
                    problems.append(f"{self.FILES[key]} is missing")
                continue
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["job_ids"] != ids:
                problems.append(f"{path.name}: job id order differs from jobs.csv")
            if key == "ids_emb":
                emb_path = d / self.FILES["emb"]
                rows = [np.load(emb_path, mmap_mode="r").shape[0]] if emb_path.exists() else []
            if any(r != len(ids) for r in rows):
                problems.append(f"{path.name}: matrix rows {rows} != {len(ids)} jobs")
        if problems:
            raise ArtifactIntegrityError("Job id files are inconsistent -> " + "; ".join(problems))

    def recommend(self, resume_text, top_k=None, method=None, use_cross_encoder=None,
                  candidate_pool=None, rrf_k=None, word_weight=None, apply_no_match=True,
                  standardize=True) -> dict:
        """Recommend jobs for one resume text. Always returns a dict; see module docstring."""
        t0 = time.perf_counter()
        cfg, fm, gate = self.config, self.config["final_model"], self.config["no_match"]
        method = method or fm["method"]
        use_ce = fm["use_cross_encoder"] if use_cross_encoder is None else use_cross_encoder
        requested = cfg['top_k'] if top_k is None else top_k
        if isinstance(requested, bool) or not isinstance(requested, (int, np.integer)) or requested < 1:
            raise ValueError('top_k must be a positive integer')
        top_k = int(requested)
        if method == 'hybrid':
            h = cfg['hybrid_experiment']
            candidate_pool = h['candidate_pool'] if candidate_pool is None else candidate_pool
            rrf_k = h['rrf_k'] if rrf_k is None else rrf_k
            word_weight = h['word_weight'] if word_weight is None else word_weight
        pool = int(candidate_pool or fm["candidate_pool"])
        rrf_k = int(rrf_k or fm["rrf_k"])
        if method not in METHODS:
            raise ValueError(f"method must be one of {METHODS}")
        if method != "tfidf" and not self.embeddings_ready:
            raise RuntimeError(f"method={method!r} needs job embeddings (not loaded).")
        query = prepare_query(resume_text)          # type / empty / very-short checks on the raw text
        std = self.standardize(resume_text) if standardize else None
        if std is not None:                          # the SAME standardisation the evaluation uses
            query = std["model_query"]
        input_info = {"format": std["input_format"] if std else "raw_text",
                      "contract_version": INPUT_CONTRACT_VERSION,
                      "n_declared_skills": len(std["skills"]) if std else None,
                      "model_query_preview": query[:400]}
        n_jobs = len(self.jobs)
        top_k = min(max(1, top_k), n_jobs)
        pool = min(max(top_k, pool), n_jobs)

        S_tf = self.tfidf_scores([query], word_weight)
        S_em = self.embedding_scores([query]) if method in ("embedding", "hybrid") else None
        pool_idx, final_idx, final_score, base, ce = self.rank_candidates(
            query, S_tf, S_em, method, pool, rrf_k, use_ce)
        label = f"{method}_cross_encoder" if use_ce else method
        tf_top = float(S_tf[0].max())
        em_top = float(S_em[0].max()) if S_em is not None else None
        confidence = {"tfidf_top_score": tf_top, "embedding_top_score": em_top,
                      "tfidf_threshold": gate["query_min"], "embedding_threshold": None,
                      "no_match_thresholds": dict(gate),
                      "domain_skills_recognised": known_skill_count(query, self.skill_vocabulary)}
        text_lower = query.casefold()
        reason = None
        keep = np.ones(len(final_idx), dtype=bool)
        if apply_no_match and gate["enabled"]:
            skill_scores = self.candidate_skill_scores(query, final_idx)
            keep, reason = apply_no_match_filter(S_tf[0][final_idx], skill_scores, gate, tf_top,
                                                 domain_skills=confidence["domain_skills_recognised"])
        # Filter the complete candidate pool BEFORE limiting to top_k.
        selected_positions = np.flatnonzero(keep)[:top_k]
        years = stated_years_of_experience(query)
        recs = []
        for pos in selected_positions:
            j = int(final_idx[pos])
            title = str(self.jobs.job_title.iloc[j])
            matched = self.matched_skills(text_lower, j)
            recs.append({
                "rank": len(recs) + 1, "job_id": str(self.job_ids[j]), "job_title": title,
                "category": str(self.jobs.category.iloc[j]),
                "score": _jsonable(final_score[pos]),
                "tfidf_score": _jsonable(S_tf[0][j]),
                "semantic_score": _jsonable(S_em[0][j]) if S_em is not None else None,
                "rrf_score": _jsonable(base[0][j]) if method == "hybrid" else None,
                "cross_encoder_score": _jsonable(ce[np.flatnonzero(pool_idx == j)[0]]) if ce is not None else None,
                "matched_skills": matched, "n_matched_skills": len(matched),
                "seniority_flag": seniority_flag(title, years)})
        status = "no_match" if not recs else ("ok" if len(recs) == requested else "partial")
        message = {"ok": f"Found {len(recs)} suitable jobs.",
                   "partial": f"Only {len(recs)} of {top_k} requested jobs were close enough to the resume; "
                              "weaker candidates were omitted.",
                   "no_match": "No suitable job was found in the current job dataset for this resume."}[status]
        if status == "no_match" and reason:
            confidence["reason"] = reason
        return {"status": status, "message": message, "method": label, "top_k_requested": int(requested),
                "n_returned": len(recs), "confidence": confidence, "recommendations": recs,
                "resume_stated_years": years, "input": input_info, "latency_sec": time.perf_counter() - t0,
                "model_version": __version__, "configuration_id": _sha256(json.dumps(self.config, sort_keys=True))[:16],
                "component_availability": {"tfidf": True, "semantic": S_em is not None, "cross_encoder": use_ce},
                "no_match_reason": reason if not recs else None,
                "processing_warnings": (["Very short resume; limited evidence"] if len(resume_text.split()) < 5 else []) + ["Similarity is not a calibrated probability; source skill claims are unverified"],
                "score_semantics": "raw retrieval similarity; legacy confidence field contains score evidence only"}

    def score_jobs_batch(self,texts,include_semantic=False):
            return [self.score_jobs(t,include_semantic=include_semantic) for t in texts]


def _merge(base: dict, override: dict) -> dict:
    out = json.loads(json.dumps(base))
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _check_library_versions(config):
    saved = config.get("library_versions", {})
    try:
        import sklearn
        if saved.get("scikit-learn") and saved["scikit-learn"] != sklearn.__version__:
            warnings.warn(f"Artifacts were built with scikit-learn {saved['scikit-learn']}, "
                          f"current is {sklearn.__version__}; rebuild artifacts if loading fails.")
    except ImportError:
        pass


_SINGLETON = {}


def recommend_jobs(resume_text, top_k=5, artifacts_dir=None, **kwargs) -> dict:
    """Convenience function for the web app: loads artifacts once, then recommends."""
    key = str(Path(artifacts_dir or DEFAULT_ARTIFACTS_DIR).resolve())
    if key not in _SINGLETON:
        _SINGLETON[key] = JobRecommender.load(key)
    return _SINGLETON[key].recommend(resume_text, top_k=top_k, **kwargs)


def score_jobs(resume_text, artifacts_dir=None, **kwargs):
    """Scores of ALL jobs for one resume (DataFrame sorted by rank). Convenience wrapper like recommend_jobs()."""
    key = str(Path(artifacts_dir or DEFAULT_ARTIFACTS_DIR).resolve())
    if key not in _SINGLETON:
        _SINGLETON[key] = JobRecommender.load(key)
    return _SINGLETON[key].score_jobs(resume_text, **kwargs)


def cli_main(argv=None):
    """Offline CLI over the same public interfaces; no fitting or downloads."""
    import argparse
    parser=argparse.ArgumentParser(description='CareerMatch WP2 offline recommendation')
    parser.add_argument('--resume',type=Path,required=True)
    parser.add_argument('--artifacts',type=Path,default=DEFAULT_ARTIFACTS_DIR)
    parser.add_argument('--top-k',type=int,default=5)
    parser.add_argument('--scores',action='store_true')
    parser.add_argument('--include-semantic',action='store_true')
    args=parser.parse_args(argv);text=args.resume.read_text(encoding='utf-8-sig')
    if args.scores:
        frame=score_jobs(text,artifacts_dir=args.artifacts,include_semantic=args.include_semantic)
        print(frame.to_json(orient='records'))
    else:print(json.dumps(recommend_jobs(text,args.top_k,artifacts_dir=args.artifacts),ensure_ascii=False,allow_nan=False))
    return 0

if __name__=='__main__':raise SystemExit(cli_main())


if __name__ == "__main__":      # python recommender.py "resume text ..."
    import sys
    text = " ".join(sys.argv[1:]) or sys.stdin.read()
    print(json.dumps(recommend_jobs(text), ensure_ascii=False, indent=2))
