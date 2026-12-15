"""Skill-gap output shares exactly the ranking skill evidence."""
from .skill_matching import match_skills
def analyze_skill_gap(candidate_profile,job_profile,config):
 gap=match_skills(candidate_profile,job_profile,config)
 return {**gap,'skill_coverage':gap['required_coverage'],'suggested_skills_to_learn':gap['missing_required_skills'][:10],
 'interpretation':'Missing means not observed in the supplied profile, not confirmed absence or lack of proficiency'}
