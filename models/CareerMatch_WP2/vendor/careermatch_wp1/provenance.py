"""D16: safe claims and restricted downstream feature projections."""
import json
import re
import pandas as pd
from .skill_extraction import split_sections, source_skills_only, extract_resume_skills
from .text_preprocessing import clean_text
from .data_validation import LABELS, model_features


def build_safe_datasets(tables):
    cv, job, matches = (tables[k] for k in ("cv", "job", "matches"))
    sections = cv.resume_text.map(split_sections)
    claims = cv.resume_text.map(source_skills_only)
    safe_cv = pd.DataFrame({"candidate_id": cv.candidate_id,
        "candidate_objective_unverified": sections.map(lambda x: x.get("objective", "")),
        "candidate_declared_skills_json": claims.map(lambda x: json.dumps(x, ensure_ascii=False)),
        "candidate_skills_provenance": "dataset_composite_skills_section_unverified",
        "candidate_text_provenance": "skills_section_only_unverified",
        "candidate_text_processed": claims.map(lambda x: "; ".join(x)),
        "education_level": pd.Series([None]*len(cv), dtype="string"),
        "years_experience": pd.Series([None]*len(cv), dtype="Float64"),
        "education_status": "unknown_contaminated_source", "experience_status": "unknown_contaminated_source"})
    from .resume_parser import process_job_text
    job_parsed = job.job_description.map(process_job_text)
    safe_job = pd.DataFrame({"job_id": job.job_id, "job_description_source": job.job_description,
        "job_description_processed": job.job_description.map(clean_text),
        "job_required_skills_json": job_parsed.map(lambda r: json.dumps(r['required_skills'])),
        "job_preferred_skills_json": job_parsed.map(lambda r: json.dumps(r['preferred_skills'])),
        "job_mentioned_skills_json": job_parsed.map(lambda r: json.dumps(r['mentioned_skills'])),
        "job_skill_evidence_json": job_parsed.map(lambda r: json.dumps(r['skill_evidence'])),
        "job_text_provenance": "dataset_job_description_unverified"})
    for c in ("job_title", "category"):
        if c in job:
            safe_job[c] = job[c]
    safe_matches = matches[["candidate_id", "job_id", "label_strength"]].copy()
    if not set(safe_matches.label_strength).issubset(LABELS):
        raise ValueError("Positive-only label population violated")
    flags = pd.DataFrame({"candidate_id": cv.candidate_id})
    for field in ("target position", "objective", "skills", "education", "experience"):
        flags["has_" + field.replace(" ", "_") + ("_section" if field in {"skills", "education", "experience"} else "")] = sections.map(lambda s: field in s if field == 'objective' else bool(s.get(field)))
    flags['has_nonempty_objective'] = sections.map(lambda s: bool(s.get('objective')))
    flags["experience_contains_at_least"] = sections.map(lambda s: bool(re.search(r"\bat\s+least\s+\d+", s.get("experience", ""), re.I)))
    flags["objective_claims_fresher"] = sections.map(lambda s: bool(re.search(r"\bfresher\b|\bno experience\b", s.get("objective", ""), re.I)))
    flags["possible_objective_experience_conflict"] = flags.objective_claims_fresher & flags.experience_contains_at_least
    report = {"dataset_rows": {k: len(v) for k,v in tables.items()}, "flags": {c: int(flags[c].sum()) for c in flags if c != "candidate_id"},
              "label_counts": safe_matches.label_strength.value_counts().to_dict(), "interpretation": "Composite-text evidence; original construction process unverified",
              "candidate_skill_policy": "Explicit Skills sections only; unverified claims; source list is not a validated vocabulary",
              "objective_policy": "Audit metadata only, never model input", "label_policy": "Observed positive-strength pairs; missing pairs unknown; no hiring ground truth",
              "unknown_policy": "Candidate education and experience withheld as unknown", "scientific_accuracy": "not independently measured"}
    outputs = {"cv_provenance_safe": safe_cv, "job_provenance_safe": safe_job, "matches_positive_only": safe_matches, "cv_provenance_flags": flags,
               "cv_model_inputs": model_features(safe_cv, "cv"), "job_model_inputs": model_features(safe_job, "job")}
    return outputs, report
