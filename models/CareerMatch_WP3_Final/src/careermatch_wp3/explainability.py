"""Explanations reconstruct the actual operational fusion, not causal effects."""
from .hybrid_matching import contributions
def explain_recommendation(candidate_profile,recommendation):
 raw=recommendation['normalized_components'];score,effective,terms=contributions(raw,recommendation['configured_weights'])
 expected=recommendation['hybrid_score']
 if score is not None and abs(score-expected)>1e-10:raise ValueError('Explanation does not reconstruct the hybrid score')
 positive=sorted([{'component':k,'contribution':v} for k,v in terms.items() if v is not None and v>0],key=lambda x:-x['contribution'])
 return {'component_contributions':terms,'effective_weights':effective,'reconstructed_score':score,'positive_factors':positive,'unmet_requirements':recommendation['skill_gap']['missing_required_skills'],'warning':'Weighted score attribution is descriptive, not causal evidence or calibrated suitability probability'}
