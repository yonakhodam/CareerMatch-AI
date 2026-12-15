"""Read authoritative WP1 outputs without rerunning or modifying WP1."""
import hashlib
import json
from pathlib import Path
import pandas as pd
from careermatch_wp1.data_loader import load_table, sha256
from careermatch_wp1.text_preprocessing import clean_text
from careermatch_wp1.skill_extraction import source_skills_only, split_sections, parse_skills, extract_resume_skills, normalize_skill

CONTRACT_VERSION=2

def build_query(skills):
    return '; '.join(sorted({normalize_skill(s) for s in skills if normalize_skill(s)}))

def standardize_resume(resume_text,skill_vocabulary=None):
    if not isinstance(resume_text,str):raise TypeError('resume_text must be a string')
    if not clean_text(resume_text):raise ValueError('resume_text must not be empty')
    sections=split_sections(resume_text)
    labelled=any(k in sections for k in ['skills','technical skills','key skills','core competencies','technologies','tech stack'])
    skills=source_skills_only(resume_text) if labelled else extract_resume_skills(resume_text)
    if not labelled and skill_vocabulary is not None:skills=[s for s in skills if s in skill_vocabulary]
    # A negated phrase is not a positive claim. Unknown source-list terms stay
    # auditable strings; they are not silently promoted to verified proficiency.
    import re
    skills=[s for s in skills if not re.match(r'^(?:no|not|without|never|lack)\b',s,re.I)]
    return {'model_query':build_query(skills),'objective':'','skills':skills,'input_format':'wp1_skills_section_unverified' if labelled else 'wp1_lexical_claims_unverified',
            'contract_version':CONTRACT_VERSION,'ignored_sections':sorted(k for k in sections if 'skill' not in k),'provenance':'unverified_candidate_claims; not proficiency'}

def load_authoritative(root):
    root=Path(root)
    manifest_path=root/'config/dataset_manifest.json'
    if not manifest_path.exists():manifest_path=root/'config/wp1_dataset_manifest.json'
    manifest=json.loads(manifest_path.read_text(encoding='utf8'))
    selected={Path(e['path']).stem:e for e in manifest['files']}
    tables={}
    for kind,name in [('cv','cv_provenance_safe'),('job','job_provenance_safe'),('matches','matches_positive_only')]:
        e=selected[name];p=root/e['path']
        if not p.exists():p=root/'data/wp1'/Path(e['path']).name
        if sha256(p)!=e['sha256']:raise ValueError(f'WP1 fingerprint mismatch: {p.name}')
        tables[kind]=load_table(p)
        if len(tables[kind])!=e['rows'] or list(tables[kind])!=e['columns']:raise ValueError('WP1 schema/count mismatch')
    cv,job,m=tables['cv'],tables['job'],tables['matches']
    if not cv.candidate_id.is_unique or not job.job_id.is_unique or m.duplicated(['candidate_id','job_id']).any():raise ValueError('Duplicate upstream keys')
    if not m.candidate_id.isin(cv.candidate_id).all() or not m.job_id.isin(job.job_id).all():raise ValueError('Invalid WP1 relationships')
    if not set(m.label_strength)<={'weak_positive','medium_positive','strong_positive'}:raise ValueError('Nonpositive labels')
    if not cv.education_level.eq('').all() or not cv.years_experience.eq('').all():raise ValueError('Expected unknown candidate attributes')
    tables['manifest']=manifest
    return tables

def job_catalog(job):
    """Use source job description alone as matching text; titles are display data."""
    jobs=job[['job_id','job_title','category']].copy()
    jobs['job_document']=job.job_description_processed.map(clean_text)
    cols=['job_required_skills_json','job_preferred_skills_json','job_mentioned_skills_json']
    jobs['skills_json']=[json.dumps(sorted(set(s for c in cols for s in json.loads(row[c])))) for _,row in job.iterrows()]
    return jobs.reset_index(drop=True)
