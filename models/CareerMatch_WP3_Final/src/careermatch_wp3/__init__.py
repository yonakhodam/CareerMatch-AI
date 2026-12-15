"""WP3 hybrid matching, auditable explanations and evaluation."""
__version__='1.0.0'
from .career_match import recommend_jobs,score_jobs,match_candidate_to_jobs,analyze_skill_gap,explain_recommendation
__all__=['recommend_jobs','score_jobs','match_candidate_to_jobs','analyze_skill_gap','explain_recommendation']
