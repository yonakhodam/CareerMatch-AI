"""Compare explicit degree claims against explicit minimum degree requirements."""
LEVELS={'no_formal_education':0,'high school':1,'high_school':1,'associate':2,'bachelor':3,'master':4,'phd':5}
def assess_education(profile,job):
 req=job.get('education_requirement',{});status=req.get('status','unknown');level=profile.get('education_level');minimum=req.get('minimum_level');base={'candidate_level':level,'required_level':minimum,'score':None,'qualification_verification':'explicit claim only; field of study/equivalence not independently validated'}
 if status=='no_explicit_requirement':return {**base,'status':'no_explicit_requirement'}
 if status!='explicit_requirement':return {**base,'status':'unknown_job_requirement'}
 if level is None:return {**base,'status':'unknown_candidate_information'}
 a=LEVELS.get(str(level).casefold());b=LEVELS.get(str(minimum).casefold())
 if a is None or b is None:return {**base,'status':'unknown_candidate_information' if a is None else 'unknown_job_requirement'}
 match=a>=b
 return {**base,'score':float(match),'status':'confirmed_match' if match else 'confirmed_mismatch'}
