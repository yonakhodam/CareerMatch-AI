"""Heuristic review flags never become verified relevance errors."""
def review_flags(recommendation):
 flags=[]
 if not recommendation['matched_skills']:flags.append('no_observed_skill_overlap')
 if recommendation['missing_required_skills']:flags.append('unobserved_required_skills')
 for kind in ['experience','education']:
  if recommendation[kind+'_assessment']['status']=='confirmed_mismatch':flags.append(kind+'_explicit_claim_below_requirement')
 return {'review_flags':flags,'verified_relevance_error':None,'review_status':'PENDING_HUMAN_REVIEW' if flags else 'NOT_FLAGGED','interpretation':'Heuristic review priority, never an adjudicated false recommendation'}
