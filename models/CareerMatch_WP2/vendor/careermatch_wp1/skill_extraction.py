"""Deterministic lexical extraction with evidence and conservative exclusions."""
import ast
import json
import re
from functools import lru_cache
from importlib.resources import files
from .text_preprocessing import clean_text


def resource(name):
    return json.loads(files("careermatch_wp1").joinpath("resources", name).read_text(encoding="utf8"))


@lru_cache(maxsize=1)
def aliases():
    return resource("skill_aliases.json")


def normalize_skill(value):
    s = clean_text(value).casefold()
    return aliases().get(s, s)


def parse_skills(value):
    """Parse a strict list or a documented legacy delimited string.

    Malformed structured values raise, rather than becoming arbitrary skills.
    Validation reports these errors without modifying the original fields.
    """
    if value is None or clean_text(value).casefold() in {"", "nan", "null", "none"}:
        return []
    if isinstance(value, str):
        raw = value.strip()
        if raw.startswith(("[", "{", "(")):
            try:
                value = json.loads(raw)
            except json.JSONDecodeError:
                try:
                    value = ast.literal_eval(raw)
                except (ValueError, SyntaxError) as exc:
                    raise ValueError("Malformed structured skill field") from exc
        else:
            value = re.split(r"[,;|\n]+", raw)
    if not isinstance(value, (list, tuple)) or any(not isinstance(s, str) for s in value):
        raise ValueError("Skill field must be a list of strings")
    return sorted({normalize_skill(s) for s in value if normalize_skill(s)})


HEADER = re.compile(r"(?im)(?<!\w)(target\s+position|objective|technical\s+skills|core\s+competencies|key\s+skills|skills|technologies|tech\s+stack|education|qualifications|work\s+experience|experience|employment|projects|summary|certifications|references)\s*(?::|(?=\n|$))")


def split_sections(value):
    text = clean_text(value)
    matches = list(HEADER.finditer(text))
    result = {}
    for i, m in enumerate(matches):
        key = re.sub(r"\s+", " ", m.group(1).lower())
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        result.setdefault(key, []).append(text[m.end():end].strip())
    return {k: "\n".join(v) for k, v in result.items()}


def source_skills_only(value):
    sections = split_sections(value)
    items = []
    for heading in ("skills", "technical skills", "core competencies", "key skills", "technologies", "tech stack"):
        for item in re.split(r"[,;|\n•]+", sections.get(heading, "")):
            item = normalize_skill(item)
            if item and len(item) <= 80:
                items.append(item)
    return sorted(set(items))


NEGATION = re.compile(r"\b(?:no|not|never|without|lack|lacking|don't|do not|have not|haven't)\b", re.I)
REQUIREMENT = re.compile(r"\b(?:require[ds]?|requirements?|must have|at least|minimum|seeking|preferred|ideal candidate|applicants?|job advertisement)\b", re.I)


def clause_context(text, start, end):
    # Periods inside .NET / Node.js are not sentence boundaries.
    left = max(text.rfind("\n", 0, start), text.rfind(";", 0, start)) + 1
    prefix = text[left:start]
    prefix = re.split(r"[.!?]\s+|\bbut\s+|\bhowever\s+", prefix, flags=re.I)[-1]
    right = re.split(r"\n|;|[.!?]\s+", text[end:], maxsplit=1)[0]
    return prefix, text[start:end] + right


def is_negated(text, start, end):
    prefix, suffix = clause_context(text, start, end)
    return bool(NEGATION.search(prefix[-90:]) or re.search(r"\b(?:not held|not completed|none|no experience)\b", suffix[:55], re.I))


def is_requirement(text, start, end):
    prefix, suffix = clause_context(text, start, end)
    return bool(REQUIREMENT.search(prefix + suffix))


@lru_cache(maxsize=1)
def matcher():
    vocab = set(resource("skill_vocabulary.json")["skills"])
    terms = {s: s for s in vocab}
    terms.update({a: c for a, c in aliases().items() if c in vocab})
    pattern = re.compile(r"(?<![\w.+#-])(?:" + "|".join(re.escape(s) for s in sorted(terms, key=lambda x: (-len(x), x))) + r")(?![\w+#-]|\.[A-Za-z0-9])", re.I)
    return pattern, terms


def extract_skill_evidence(value, context="candidate"):
    if context not in {"candidate", "job"}:
        raise ValueError("context must be candidate or job")
    text = clean_text(value)
    pattern, terms = matcher()
    evidence = []
    for m in pattern.finditer(text):
        negated = is_negated(text, m.start(), m.end())
        requirement = is_requirement(text, m.start(), m.end())
        prefix, suffix = clause_context(text, m.start(), m.end())
        preferred = bool(re.search(r"\b(?:preferred|desirable|nice to have|a plus)\b", prefix + suffix, re.I))
        job_status = "job_preferred_requirement" if preferred else "job_requirement" if requirement else "job_mention"
        evidence.append({"skill": terms[m.group().casefold()], "start": m.start(), "end": m.end(), "text": m.group(), "negated": negated,
                         "status": "negated" if negated else (job_status if context == "job" else "job_requirement" if requirement or preferred else "observed_claim"),
                         "offset_basis": "processed_text"})
    return evidence


def extract_resume_skills(value, context="candidate"):
    allowed = {"observed_claim"} if context == "candidate" else {"job_mention", "job_requirement", "job_preferred_requirement"}
    return sorted({e["skill"] for e in extract_skill_evidence(value, context) if e["status"] in allowed})
