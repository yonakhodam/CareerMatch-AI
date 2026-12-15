"""Compare explicit experience evidence; unknown information stays unavailable."""
import math
def assess_experience(profile,job):
 required=job.get('experience_requirement',{});status=required.get('status','unknown');years=profile.get('years_experience')
 base={'candidate_years':years,'required_years':required.get('minimum_years'),'score':None,'qualification_verification':'candidate claim, not independently verified'}
 if status=='no_explicit_requirement':return {**base,'status':'no_explicit_requirement'}
 if status!='explicit_requirement':return {**base,'status':'unknown_job_requirement'}
 if years is None:return {**base,'status':'unknown_candidate_information'}
 if isinstance(years,bool) or not isinstance(years,(int,float)) or not math.isfinite(years) or years<0:raise ValueError('years_experience must be a finite nonnegative number or null')
 minimum=required['minimum_years'];score=1. if minimum==0 else min(1.,years/minimum)
 return {**base,'score':score,'status':'confirmed_match' if years>=minimum else 'confirmed_mismatch','relevance_scope':'Explicit stated duration; occupation-specific relevance is unknown unless separately evidenced'}
