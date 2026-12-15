"""Auditable schema and relationship checks, with explicit model allowlists."""
import json
import pandas as pd
from .skill_extraction import parse_skills

REQUIRED = {"cv": ["candidate_id", "resume_text", "clean_skills"], "job": ["job_id", "job_description", "clean_skills"], "matches": ["candidate_id", "job_id", "label_strength"]}
KEYS = {"cv": ["candidate_id"], "job": ["job_id"], "matches": ["candidate_id", "job_id"]}
LABELS = {"weak_positive", "medium_positive", "strong_positive"}
FEATURES = {"cv": ["candidate_id", "candidate_text_processed", "candidate_declared_skills_json", "candidate_skills_provenance"],
            "job": ["job_id", "job_description_processed", "job_required_skills_json", "job_text_provenance"]}
RESTRICTED = {"final_score", "raw_score", "semantic_score", "skill_score", "position_score", "category_score", "experience_score", "education_score", "candidate_rank", "candidate_rank_pct", "label_strength", "embedding", "years_experience", "inferred_category", "target_position", "resume_text"}


def validate_dataset(name, df):
    missing = sorted(set(REQUIRED[name]) - set(df.columns))
    issues = []
    def add(kind, mask, column=""):
        for idx in df.index[mask]:
            issues.append({"dataset": name, "source_index": int(idx), "kind": kind, "column": column,
                           "record_id": "|".join(str(df.at[idx, k]) for k in KEYS[name] if k in df)})
    if df.columns.duplicated().any():
        missing.append("duplicate_column_names")
    for k in KEYS[name]:
        if k in df:
            add("missing_identifier", df[k].isna() | df[k].astype("string").str.strip().eq(""), k)
            add("identifier_whitespace", df[k].astype("string").ne(df[k].astype("string").str.strip()).fillna(False), k)
    if all(k in df for k in KEYS[name]):
        add("duplicate_key", df.duplicated(KEYS[name], keep=False))
    for c in ("resume_text", "job_description"):
        if c in df:
            add("empty_text", df[c].isna() | df[c].astype("string").str.strip().str.casefold().isin(["", "nan", "none", "null"]), c)
    for c in ("clean_skills", "clean_skills_json"):
        if c in df:
            for idx, value in df[c].items():
                try:
                    if c.endswith("_json") and str(value).strip():
                        parsed = json.loads(value)
                        if not isinstance(parsed, list) or any(not isinstance(s, str) for s in parsed):
                            raise ValueError("Not a string list")
                    parse_skills(value)
                except (ValueError, TypeError):
                    mask = df.index == idx
                    add("malformed_skills", mask, c)
    if "clean_skills" in df and "clean_skills_json" in df:
        for idx, row in df.iterrows():
            try:
                if parse_skills(row.clean_skills) != parse_skills(row.clean_skills_json):
                    add("skill_columns_disagree", df.index == idx)
            except ValueError:
                pass  # The malformed-field issue above already carries the evidence.
    if name == "matches" and "label_strength" in df:
        add("invalid_label", ~df.label_strength.isin(LABELS), "label_strength")
    for c in df:
        if c.endswith("_score") or c == "candidate_rank_pct":
            n = pd.to_numeric(df[c], errors="coerce")
            add("invalid_score", n.isna() | ~n.between(0, 1), c)
        elif c in {"years_required", "years_experience", "candidate_rank"}:
            n = pd.to_numeric(df[c], errors="coerce")
            present = df[c].notna() & df[c].astype("string").str.strip().ne("")
            add("invalid_numeric", present & (n.isna() | n.lt(0) | n.eq(float("inf"))), c)
    return {"rows": len(df), "columns": list(df.columns), "missing_required_columns": missing, "empty_table": len(df) == 0, "issues": issues}


def validate_tables(cv, job, matches, strict=False):
    tables = {"cv": cv, "job": job, "matches": matches}
    result = {k: validate_dataset(k, v) for k, v in tables.items()}
    relationships = {}
    for fk, parent, pk in (("candidate_id", cv, "candidate_id"), ("job_id", job, "job_id")):
        if fk in matches and pk in parent:
            bad = ~matches[fk].isin(parent[pk])
            relationships[fk] = {"invalid_count": int(bad.sum()), "source_indices": [int(i) for i in matches.index[bad]]}
    fatal_kinds = {"missing_identifier", "identifier_whitespace", "duplicate_key", "invalid_label"}
    errors = [k for k, r in result.items() if r["missing_required_columns"] or r["empty_table"] or any(i["kind"] in fatal_kinds for i in r["issues"])]
    if any(v["invalid_count"] for v in relationships.values()):
        errors.append("foreign_keys")
    report = {"datasets": result, "relationships": relationships, "errors": errors, "valid": not errors}
    if strict and errors:
        raise ValueError(f"Dataset contract failed: {errors}")
    return report


def model_features(df, kind):
    """Always select exact allowed columns; never infer features from dtype."""
    if kind not in FEATURES:
        raise ValueError("Only cv and job model inputs are defined")
    missing = set(FEATURES[kind]) - set(df)
    if missing:
        raise ValueError(f"Missing safe feature fields: {sorted(missing)}")
    return df.loc[:, FEATURES[kind]].copy()
