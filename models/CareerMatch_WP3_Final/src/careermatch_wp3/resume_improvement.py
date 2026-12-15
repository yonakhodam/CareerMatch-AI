"""Actionable suggestions never advise inventing qualifications."""
def suggestions(gap,experience,education):
 out=[]
 if gap['missing_required_skills']:out.append('If you already possess these skills, add truthful project or work evidence: '+', '.join(gap['missing_required_skills'][:5])+'. Otherwise consider learning them.')
 if gap['missing_preferred_skills']:out.append('Optional development areas: '+', '.join(gap['missing_preferred_skills'][:5])+'.')
 if experience['status']=='unknown_candidate_information':out.append('Add accurate employment dates and relevant responsibilities; experience is currently unknown.')
 if education['status']=='unknown_candidate_information':out.append('Clarify completed qualifications truthfully; education is currently unknown.')
 if not out:out.append('Add concrete, truthful examples demonstrating the listed skills; similarity is not a hiring guarantee.')
 return out
