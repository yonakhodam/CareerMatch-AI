"""Standalone text/profile -> WP1 -> WP2 -> WP3 -> explainable JSON API."""
import argparse,json,math,sys,time
from functools import lru_cache
from pathlib import Path
import numpy as np
import pandas as pd
from . import __version__
from .model_loader import release_root,read_config,verify_artifacts,digest,configuration_id
from .wp2_adapter import WP2Adapter
from .skill_matching import match_skills,canonical_skills
from .experience_matching import assess_experience
from .education_matching import assess_education
from .hybrid_matching import fuse,contributions,validate_weights
from .score_normalization import normalize
from .ranking_engine import rank,retrieval_mask
from .skill_gap import analyze_skill_gap as gap_analysis
from .resume_improvement import suggestions
from .explainability import explain_recommendation
FORBIDDEN={'final_score','raw_score','label_strength','ground_truth','relevance','candidate_rank','candidate_rank_pct','semantic_score','skill_score','experience_score','education_score','gender','age','nationality','name','photo'}
class CareerMatch:
 def __init__(self,wp2_root=None,root=None):
  self.root=release_root(root);verify_artifacts(self.root);self.adapter=WP2Adapter(wp2_root,self.root)
  self.jobs=json.loads((self.root/'data/job_profiles.json').read_text(encoding='utf8'));self.ids=[j['job_id'] for j in self.jobs]
  self.skills=read_config('skill_matching_config.json',self.root);self.weights=validate_weights(read_config('hybrid_weights.json',self.root));self.ranking=read_config('ranking_config.json',self.root);self.normalization=read_config('score_normalization_config.json',self.root)
  self.configuration_id=configuration_id(self.root)
 def profile(self,value):
  if isinstance(value,str):
   if not value.strip():raise ValueError('resume_text must not be empty')
   parsed=self.adapter.parse(value);std=self.adapter.rec.standardize(value)
   return {'resume_text':value,'skills':std['skills'],'years_experience':parsed['years_experience'],'education_level':parsed['education_level'],'provenance':{'skills':std['provenance'],'experience':parsed['experience']['status'],'education':parsed['education']['status']}}
  if not isinstance(value,dict):raise TypeError('Expected resume text or a structured candidate profile')
  if FORBIDDEN&set(value):raise ValueError('Forbidden operational/profile fields: '+', '.join(sorted(FORBIDDEN&set(value))))
  if 'schema_version' in value and 'processed_text' in value:
   if value.get('processing_status')!='success':raise ValueError('WP1 parser did not produce accessible resume text')
   return self.profile(value['processed_text'])
  from jsonschema import validate
  validate(value,read_config('input_contract.json',self.root))
  if 'resume_text' in value and 'skills' not in value:return self.profile(value['resume_text'])
  result={'skills':canonical_skills(value.get('skills',[])),'years_experience':value.get('years_experience'),'education_level':value.get('education_level'),'provenance':value.get('provenance',{'status':'explicit_user_claims_unverified'})}
  years=result['years_experience']
  if years is not None and (isinstance(years,bool) or not isinstance(years,(int,float)) or not math.isfinite(years) or years<0):raise ValueError('years_experience must be finite and nonnegative or null')
  result['resume_text']='Skills: '+', '.join(result['skills'])
  return result
 def components(self,profile,wp2_frame):
  source=self.ranking['semantic_source'];base=wp2_frame['semantic_score' if source=='wp2_semantic' else 'tfidf_score'].to_numpy(dtype=float)
  skill=[match_skills(profile,j,self.skills) for j in self.jobs];exp=[assess_experience(profile,j) for j in self.jobs];edu=[assess_education(profile,j) for j in self.jobs]
  raw={'semantic':base,'skill':np.array([np.nan if x['score'] is None else x['score'] for x in skill]),'experience':np.array([np.nan if x['score'] is None else x['score'] for x in exp]),'education':np.array([np.nan if x['score'] is None else x['score'] for x in edu])}
  normalized={k:normalize(v,k,self.normalization) if k in self.normalization.get('references',{}) else v.copy() for k,v in raw.items()}
  return raw,normalized,skill,exp,edu
 def score_profile(self,value,candidate_pool=None):
  profile=self.profile(value);text=profile['resume_text'];need=self.weights['semantic']>0 and self.ranking['semantic_source']=='wp2_semantic'
  f=self.adapter.score(text,include_semantic=need);raw,norm,skill,exp,edu=self.components(profile,f);score=fuse(norm,self.weights)
  universe=retrieval_mask(f.tfidf_score.to_numpy(),self.ids,candidate_pool);gate,reason=self.adapter.gate(text)
  order=rank(score,self.ids,universe);rows=[]
  def scalar(x):return None if not np.isfinite(x) else float(x)
  for index in order:
   i=int(index);job=self.jobs[i];raw_one={k:scalar(v[i]) for k,v in raw.items()};norm_one={k:scalar(v[i]) for k,v in norm.items()};value,effective,terms=contributions(norm_one,self.weights)
   gap=gap_analysis(profile,job,self.skills)
   row={'job_id':job['job_id'],'job_title':job['job_title'],'category':job['category'],'job_index':i,'rank':len(rows)+1,'hybrid_score':value,'tfidf_score':float(f.tfidf_score.iloc[i]),'semantic_score':scalar(f.semantic_score.iloc[i]),'skill_score':skill[i]['score'],'experience_score':exp[i]['score'],'education_score':edu[i]['score'],'raw_components':raw_one,'normalized_components':norm_one,'configured_weights':self.weights,'effective_weights':effective,'component_contributions':terms,'semantic_component_source':self.ranking['semantic_source'],'matched_skills':sorted(set(gap['matched_required_skills']+gap['matched_preferred_skills']+gap['matched_mentioned_skills'])),'missing_required_skills':gap['missing_required_skills'],'missing_preferred_skills':gap['missing_preferred_skills'],'skill_coverage':gap['skill_coverage'],'experience_assessment':exp[i],'education_assessment':edu[i],'skill_gap':gap,'passes_no_match_gate':bool(gate[i]),'improvement_suggestions':suggestions(gap,exp[i],edu[i]),'warnings':[gap['warning'],'Qualification claims and extracted job requirements are unverified; unknown scores remain null']}
   row['explanation']=explain_recommendation(profile,row);rows.append(row)
  frame=pd.DataFrame(rows);frame.attrs.update(profile=profile,gate_reason=reason,n_jobs=len(self.jobs),n_scored=len(rows),model_version=__version__,configuration_id=self.configuration_id,score_semantics='Weighted matching evidence; not calibrated suitability probability')
  return frame
 def score_jobs(self,resume_text,candidate_pool=None):return self.score_profile(resume_text,candidate_pool)
 def recommend(self,value,top_k=5,candidate_pool=None):
  t=time.perf_counter()
  if isinstance(top_k,bool) or not isinstance(top_k,(int,np.integer)) or top_k<1:raise ValueError('top_k must be a positive integer')
  frame=self.score_profile(value,candidate_pool);profile=frame.attrs['profile']
  chosen=frame[frame.passes_no_match_gate].head(int(top_k)) if len(frame) else frame
  rows=chosen.astype(object).where(pd.notna(chosen),None).to_dict('records') if len(chosen) else []
  for i,row in enumerate(rows,1):row['rank']=i
  status='INSUFFICIENT_INFORMATION' if not profile['skills'] else 'NO_MATCH' if not rows else 'MATCH' if len(rows)>=top_k else 'LOW_CONFIDENCE'
  result={'status':status,'message':{'MATCH':'Matching evidence found in the current catalog','LOW_CONFIDENCE':'Fewer jobs satisfy the shared evidence gate','NO_MATCH':'No job passes the verified WP2 evidence gate','INSUFFICIENT_INFORMATION':'No usable skill claims were found'}[status],'model_version':__version__,'configuration_id':self.configuration_id,'top_k_requested':int(top_k),'n_returned':len(rows),'n_jobs_scored':len(frame),'recommendations':rows,'no_match_reason':frame.attrs.get('gate_reason') if not rows else None,'latency_sec':time.perf_counter()-t,'warnings':['Scores are matching evidence, not hiring probabilities','Missing skills mean not observed, not confirmed absent; qualification claims are unverified'],'upstream':'Verified WP2 v3.0.0; authoritative WP1 parser/aliases'}
  from jsonschema import validate
  validate(result,read_config('output_contract.json',self.root));json.dumps(result,allow_nan=False)
  return result
 def match_candidate_to_jobs(self,candidate_profile,jobs=None,config=None):
  if config is not None:raise ValueError('Operational configuration is frozen; use explicit research fusion utilities for alternatives')
  frame=self.score_profile(candidate_profile)
  if jobs is None:return frame
  requested=[str(j['job_id'] if isinstance(j,dict) else j) for j in jobs]
  if len(requested)!=len(set(requested)) or not set(requested)<=set(self.ids):raise ValueError('jobs must be unique known catalog IDs; arbitrary externally scored jobs are not accepted')
  return frame[frame.job_id.isin(requested)].copy()
@lru_cache(maxsize=4)
def get_engine(wp2_root=None,root=None):return CareerMatch(wp2_root,root)
def recommend_jobs(resume_text,top_k=5,**kwargs):return get_engine(kwargs.pop('wp2_root',None),kwargs.pop('root',None)).recommend(resume_text,top_k,**kwargs)
def score_jobs(resume_text,candidate_pool=None,*,wp2_root=None,root=None):return get_engine(wp2_root,root).score_jobs(resume_text,candidate_pool)
def match_candidate_to_jobs(candidate_profile,jobs=None,config=None,**kwargs):return get_engine(**kwargs).match_candidate_to_jobs(candidate_profile,jobs,config)
def analyze_skill_gap(candidate_profile,job_profile,**kwargs):
 engine=get_engine(**kwargs);return gap_analysis(engine.profile(candidate_profile),job_profile,engine.skills)
def main():
 p=argparse.ArgumentParser();p.add_argument('--resume',type=Path,required=True);p.add_argument('--top-k',type=int,default=5);p.add_argument('--scores',action='store_true');a=p.parse_args();engine=get_engine();parsed=engine.adapter.parse_file(a.resume)
 if a.scores:print(engine.score_jobs(parsed['processed_text']).drop(columns=['explanation']).to_json(orient='records'))
 else:print(json.dumps(engine.recommend(parsed,a.top_k),ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':main()
