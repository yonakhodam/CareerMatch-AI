"""Canonical WP1 aliases and IDF-weighted requirement coverage."""
import math,re
from functools import lru_cache
import numpy as np
@lru_cache(maxsize=16384)
def canonical_term(value):
 from careermatch_wp1.skill_extraction import normalize_skill
 return normalize_skill(value)
def canonical_skills(values):
 from careermatch_wp1.skill_extraction import normalize_skill
 if values is None:return []
 if not isinstance(values,(list,tuple,set)) or any(not isinstance(s,str) for s in values):raise TypeError('skills must be a sequence of strings')
 return sorted({canonical_term(s) for s in values if s.strip() and not re.match(r'^(no|not|never|without|lack)\b',s,re.I)})
@lru_cache(maxsize=512)
def expanded_claims(claims):
 from careermatch_wp1.skill_extraction import extract_resume_skills
 return tuple(sorted(set(claims)|set(extract_resume_skills('; '.join(claims)))))
def candidate_skills(profile):
 from careermatch_wp1.skill_extraction import extract_resume_skills
 claims=canonical_skills(profile.get('skills',[]))
 # Expand observed phrases using the same WP1 evidence matcher; retain originals.
 return list(expanded_claims(tuple(claims)))
def fit_idf(jobs):
 from collections import Counter
 counts=Counter(s for j in jobs for s in set(j['required_skills']+j['preferred_skills']+j['mentioned_skills']))
 weights={s:float(math.log((len(jobs)+1)/(n+1))+1) for s,n in sorted(counts.items())};cap=float(np.quantile(list(weights.values()),.9)) if weights else 1.
 return {s:min(v,cap) for s,v in weights.items()}
def coverage(candidate,required,idf):
 required=set(required)
 if not required:return None
 denom=sum(idf.get(s,1.) for s in required)
 return sum(idf.get(s,1.) for s in required if s in candidate)/denom
def match_skills(profile,job,config):
 c=set(candidate_skills(profile));req=canonical_skills(job.get('required_skills',[]));pref=canonical_skills(job.get('preferred_skills',[]));mentions=canonical_skills(job.get('mentioned_skills',[]));idf=config['idf']
 rc=coverage(c,req,idf);pc=coverage(c,pref,idf);mc=coverage(c,mentions,idf)
 parts=[(rc,.8),(pc,.2)];available=[(v,w) for v,w in parts if v is not None]
 score=sum(v*w for v,w in available)/sum(w for _,w in available) if available else mc
 return {'score':score,'required_coverage':rc,'preferred_coverage':pc,'mention_coverage':mc,
 'matched_required_skills':sorted(c&set(req)),'missing_required_skills':sorted(set(req)-c),'matched_preferred_skills':sorted(c&set(pref)),'missing_preferred_skills':sorted(set(pref)-c),
 'matched_mentioned_skills':sorted(c&set(mentions)),'evidence_status':'explicit_requirement_mentions' if available else 'mention_only_fallback' if mentions else 'unknown_job_requirements','warning':'Not observed in the resume is not proof the candidate lacks a skill'}
def score_matrix(profiles,jobs,config):
 """Sparse matrix weighted coverage; same formula as match_skills."""
 from scipy.sparse import csr_matrix
 vocab=sorted(config['idf']);lookup={s:i for i,s in enumerate(vocab)};idf=np.array([config['idf'][s] for s in vocab])
 def matrix(rows):
  indices=[];indptr=[0]
  for row in rows:indices.extend(sorted({lookup[s] for s in row if s in lookup}));indptr.append(len(indices))
  return csr_matrix((np.ones(len(indices)),indices,indptr),shape=(len(rows),len(vocab)))
 c=matrix([candidate_skills(p) for p in profiles]);out=[]
 for key in ['required_skills','preferred_skills','mentioned_skills']:
  j=matrix([x[key] for x in jobs]).multiply(idf);denom=np.asarray(j.sum(axis=1)).ravel();num=(c@j.T).toarray();out.append(np.divide(num,denom[None,:],out=np.full_like(num,np.nan),where=denom[None,:]>0))
 req,pref,mention=out;den=.8*np.isfinite(req)+.2*np.isfinite(pref)
 mixed=np.divide(.8*np.nan_to_num(req)+.2*np.nan_to_num(pref),den,out=np.full_like(req,np.nan),where=den>0)
 return np.where(den>0,mixed,mention),req,pref
