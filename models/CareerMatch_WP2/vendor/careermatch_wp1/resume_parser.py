"""Offline PDF/DOCX/TXT parsing; evidence is not verified qualification."""
import calendar
import json
import re
from datetime import date
from pathlib import Path
from .text_preprocessing import clean_text
from .skill_extraction import extract_resume_skills, extract_skill_evidence, is_negated, is_requirement, split_sections, resource

DEGREES = [("PhD", r"\b(?:ph\.?d\.?|doctorate|doctoral)\b"),
           ("Master", r"\b(?:master(?:['’]s)?|m\.?sc\.?|m\.?tech\.?|m\.?b\.?a\.?)\b"),
           ("Bachelor", r"\b(?:bachelor(?:['’]s)?|b\.?sc\.?|b\.?tech\.?|b\.?eng\.?)\b"),
           ("Associate", r"\bassociate(?:['’]s)?\b")]
WORDS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(), range(21)))
NUM = r"(?:\d{1,2}(?:\.\d+)?|" + "|".join(WORDS) + r")"
MONTHS = {name.lower(): i for i in range(1, 13) for name in (calendar.month_name[i], calendar.month_abbr[i])}
MONTH = "(?:" + "|".join(MONTHS) + ")"
DATE_TOKEN = rf"(?:(?:{MONTH})\s+|\d{{1,2}}/)?(?:19|20)\d{{2}}"
INTERVAL = re.compile(rf"(?<!\w)({DATE_TOKEN})\s*(?:-|–|—|to)\s*({DATE_TOKEN}|present|current|now)(?!\w)", re.I)


def extract_education(text):
    text = clean_text(text)
    evidence = []
    for level, pattern in DEGREES:
        for m in re.finditer(pattern, text, re.I):
            neg = is_negated(text, m.start(), m.end())
            req = is_requirement(text, m.start(), m.end())
            evidence.append({"level": level, "text": m.group(), "start": m.start(), "end": m.end(), "status": "negated" if neg else "requirement" if req else "observed_claim"})
    positive = {e["level"] for e in evidence if e["status"] == "observed_claim"}
    no_education = re.search(r"\b(?:no\s+(?:formal\s+)?education|never\s+(?:attended\s+school|received\s+formal\s+education))\b", text, re.I)
    if no_education and re.match(r"\s+(?:section|information|details|listed|provided)\b",text[no_education.end():],re.I):no_education=None
    if no_education and is_requirement(text,no_education.start(),no_education.end()):no_education=None
    if no_education:
        evidence.append({'level':None,'text':no_education.group(),'start':no_education.start(),'end':no_education.end(),'status':'explicit_no_education_claim'})
    conflict = bool(no_education and positive) or any(e["status"] == "negated" and e["level"] in positive for e in evidence)
    level = None if conflict else next((d for d, _ in DEGREES if d in positive), None)
    return {"level": level, "qualifications": sorted(positive), "status": "conflicting" if conflict else "observed_claim" if level else "no_education_claim" if no_education else "unknown", "evidence": evidence}


def _quantity(token):
    return float(WORDS[token.casefold()]) if token.casefold() in WORDS else float(token)


def _month_index(token, as_of):
    token = token.casefold().strip()
    if token in {"present", "current", "now"}:
        return as_of.year * 12 + as_of.month - 1, "month"
    if re.fullmatch(r"\d{4}", token):
        return int(token) * 12, "year"
    if "/" in token:
        month, year = map(int, token.split("/"))
    else:
        m, y = token.split()
        month, year = MONTHS[m], int(y)
    if not 1 <= month <= 12:
        raise ValueError("Invalid month")
    return year * 12 + month - 1, "month"


def extract_experience(text, as_of=None):
    """Return claims with uncertainty; concurrent intervals count once.

    Month intervals use elapsed months (exclusive end). Year intervals yield
    coarse year differences, labeled approximate. Explicit totals and dated
    periods are never added together. Contradictions produce unknown totals.
    """
    as_of = date.fromisoformat(as_of) if isinstance(as_of, str) else as_of or date.today()
    text = clean_text(text)
    patterns = [rf"\b({NUM})\s*\+?\s*(years?|yrs?|months?|mos?)\s+(?:of\s+)?(?:relevant\s+|professional\s+|work\s+)?(?:experience|internship|working)\b",
                rf"\b(?:experience|internship|work\s+experience)\s*[:\-]?\s*({NUM})\s*\+?\s*(years?|yrs?|months?|mos?)\b",
                rf"\bworked\s+(?:for\s+)?({NUM})\s*(years?|months?)\b"]
    claims, intervals, seen = [], [], set()
    for pattern in patterns:
        for m in re.finditer(pattern, text, re.I):
            if (m.start(), m.end()) in seen:
                continue
            seen.add((m.start(), m.end()))
            req = is_requirement(text, m.start(), m.end())
            neg = is_negated(text, m.start(), m.end())
            years = _quantity(m.group(1)) / (12 if m.group(2).lower().startswith("mo") else 1)
            claims.append({"text": m.group(), "start": m.start(), "end": m.end(), "years": years,
                           "status": "requirement" if req else "negated" if neg else "observed_claim",
                           "kind": "internship" if "intern" in m.group().lower() else "explicit_duration", "lower_bound": "+" in m.group()})
    for m in re.finditer(r"\b(?:no\s+(?:(?:prior|work|professional)\s+)?experience|never\s+worked|zero\s+(?:years\s+of\s+)?experience)\b", text, re.I):
        scoped = re.match(r"\s+(?:with|in|using|of|as)\b", text[m.end():], re.I)
        if not scoped and not is_requirement(text, m.start(), m.end()):
            claims.append({"text": m.group(), "start": m.start(), "end": m.end(), "years": 0.0, "status": "observed_claim", "kind": "explicit_zero", "lower_bound": False})
    section = ""
    offset = 0
    for line in text.splitlines(keepends=True):
        heading = re.match(r"\s*(education|work experience|experience|employment|skills|projects)\s*:?\s*$", line, re.I)
        if heading:
            section = heading.group(1).lower()
        role = re.search(r"\b(?:engineer|developer|analyst|scientist|manager|intern|consultant|worked|employment)\b", line, re.I)
        edu = re.search(r"\b(?:bachelor|master|phd|university|college|education)\b", line, re.I)
        if (role or section in {"work experience", "experience", "employment"}) and not edu:
            for m in INTERVAL.finditer(line):
                start, end = offset + m.start(), offset + m.end()
                if is_requirement(text, start, end) or is_negated(text, start, end):
                    continue
                try:
                    a, pa = _month_index(m.group(1), as_of)
                    b, pb = _month_index(m.group(2), as_of)
                    if a > b or b > as_of.year * 12 + as_of.month - 1 or a < 1950 * 12:
                        raise ValueError("Invalid or future interval")
                    intervals.append((a, b))
                    claims.append({"text": m.group(), "start": start, "end": end, "years": (b-a)/12, "status": "observed_claim", "kind": "employment_interval", "precision": "approximate_year" if "year" in (pa,pb) else "month", "lower_bound": False})
                except ValueError:
                    claims.append({"text": m.group(), "start": start, "end": end, "years": None, "status": "invalid_interval", "kind": "employment_interval", "lower_bound": False})
        offset += len(line)
    merged = []
    for a, b in sorted(intervals):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    interval_total = sum(b-a for a,b in merged)/12 if merged else None
    explicit = [c["years"] for c in claims if c["status"] == "observed_claim" and c["kind"] != "employment_interval"]
    distinct = sorted(set(explicit))
    # Multiple explicit values may describe different jobs; a total is unknown.
    conflicting = len(distinct) > 1 or (0 in distinct and interval_total is not None and interval_total > 0)
    if distinct and interval_total is not None and abs(max(distinct) - interval_total) > 1:
        conflicting = True
    years = None if conflicting else (distinct[0] if distinct else interval_total)
    return {"years": years, "status": "conflicting" if conflicting else "observed_claim" if years is not None else "unknown",
            "evidence": claims, "interval_union_years": interval_total, "as_of": as_of.isoformat(),
            "method": "explicit_claim_or_union_of_elapsed_intervals", "includes_internships": any("intern" in c["text"].lower() or c["kind"] == "internship" for c in claims)}


def process_resume_text(resume_text, source_file=None, as_of=None):
    original = "" if resume_text is None else str(resume_text)
    text = clean_text(original)
    edu = extract_education(text)
    exp = extract_experience(text, as_of)
    warnings = []
    if not text:
        warnings.append("Empty document; no accessible resume text")
    if edu["status"] == "unknown":
        warnings.append("Education unknown; absence is not evidence of no education")
    if exp["status"] == "unknown":
        warnings.append("Experience unknown; absence is not zero experience")
    if "conflicting" in {edu["status"], exp["status"]}:
        warnings.append("Conflicting qualification claims require review")
    result = {"schema_version": "1.0.0", "source_file": str(source_file) if source_file else None, "source_type": "text",
              "resume_text": original, "processed_text": text, "skills": extract_resume_skills(text), "education": edu, "experience": exp,
              "education_level": edu["level"], "years_experience": exp["years"],
              "processing_status": "success" if text else "failed", "warnings": warnings,
              "provenance": {"skills": "lexical_observed_claims_unverified", "skill_evidence": extract_skill_evidence(text), "offset_basis": "processed_text", "unobserved_skill_means": "unknown_not_confirmed_absent"}}
    validate_result(result)
    return result


def validate_result(result):
    from jsonschema import validate
    validate(result, resource("resume_schema.json"))
    json.dumps(result, allow_nan=False)


def read_resume_file(file_path):
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Resume file not found: {path.name}")
    if path.stat().st_size > 20_000_000:
        raise ValueError("Resume exceeds 20 MB parser limit")
    suffix = path.suffix.casefold()
    if suffix == ".txt":
        return path.read_text(encoding="utf-8-sig", errors="strict")
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF is unsupported")
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if suffix == ".docx":
        from docx import Document
        from docx.text.paragraph import Paragraph
        from docx.table import Table
        doc = Document(path)
        parts = []
        for block in doc.element.body.iterchildren():
            if block.tag.endswith('}p'):
                parts.append(Paragraph(block, doc).text)
            elif block.tag.endswith('}tbl'):
                parts.extend("\t".join(c.text for c in row.cells) for row in Table(block, doc).rows)
        return "\n".join(parts)
    raise ValueError(f"Unsupported resume type: {suffix or '(none)'}")


def process_resume_file(file_path, as_of=None):
    path = Path(file_path)
    try:
        text = read_resume_file(path)
        result = process_resume_text(text, path.name, as_of)
        result["source_type"] = path.suffix.casefold().lstrip('.')
        if not clean_text(text) and path.suffix.casefold() == ".pdf":
            result["warnings"].append("PDF has no accessible text layer; blank or scanned document; OCR is not supported")
    except Exception as exc:
        # A structured failure is the public API contract, never silent success.
        result = process_resume_text(None, path.name, as_of)
        result["source_type"] = path.suffix.casefold().lstrip('.') or "unknown"
        result["warnings"].append(f"{type(exc).__name__}: {exc}")
    validate_result(result)
    return result


def process_resume(text, **kwargs):
    """Compatibility wrapper; uses the same authoritative implementation."""
    return process_resume_text(text, **kwargs)


def process_job_text(text):
    processed = clean_text(text)
    evidence = extract_skill_evidence(processed, context="job")
    return {"job_description_source": text, "job_description_processed": processed,
            "required_skills": sorted({e['skill'] for e in evidence if e['status'] == 'job_requirement'}),
            "preferred_skills": sorted({e['skill'] for e in evidence if e['status'] == 'job_preferred_requirement'}),
            "mentioned_skills": sorted({e['skill'] for e in evidence if e['status'] == 'job_mention'}),
            "skill_evidence": evidence,
            "provenance": "lexical_job_mentions_with_explicit_requirement_markers_unverified"}
