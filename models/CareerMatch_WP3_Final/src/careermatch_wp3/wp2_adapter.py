"""Reuse verified WP2 APIs and weights, with no second embedding model."""
import importlib,json,sys
from pathlib import Path
import numpy as np
from .model_loader import upstream_root,release_root,read_config,digest
class WP2Adapter:
 def __init__(self,wp2_root=None,root=None):
  self.root=release_root(root);self.upstream=upstream_root(wp2_root)
  compatibility=read_config('wp1_wp2_compatibility.json',self.root)
  for rel,expected in compatibility['runtime_files'].items():
   p=self.upstream/rel
   if not p.is_file() or digest(p)!=expected:raise ValueError('Incompatible WP2 runtime/artifact: '+rel)
  sys.path[:0]=[str(self.upstream),str(self.upstream/'vendor')]
  self.module=importlib.import_module('recommender')
  if Path(self.module.__file__).resolve()!=self.upstream/'recommender.py':raise RuntimeError('Another recommender module is already imported; use an isolated process')
  if self.module.__version__!=compatibility['wp2_version']:raise ValueError('WP2 version mismatch')
  self.rec=self.module.JobRecommender.load(self.upstream/'artifacts')
  ids=json.loads((self.root/'data/job_ids.json').read_text(encoding='utf8'))
  if self.rec.job_ids.tolist()!=ids:raise ValueError('Ordered WP2 job IDs mismatch')
  if self.rec.job_embeddings.shape!=(len(ids),384):raise ValueError('WP2 embedding dimensions mismatch')
 def score(self,text,include_semantic=False):
  f=self.rec.score_jobs(text,include_semantic=include_semantic).sort_values('job_index').reset_index(drop=True)
  if f.job_id.tolist()!=self.rec.job_ids.tolist() or not np.isfinite(f.tfidf_score).all():raise ValueError('WP2 score alignment failure')
  return f
 def gate(self,text):
  q=self.rec.standardize(text)['model_query'];tf=self.rec.tfidf_scores([q])[0];order=np.argsort(-tf,kind='stable')[:self.rec.config['final_model']['candidate_pool']]
  skill=self.rec.candidate_skill_scores(q,order)
  keep,reason=self.module.apply_no_match_filter(tf[order],skill,self.rec.config['no_match'],float(tf.max()),self.module.known_skill_count(q,self.rec.skill_vocabulary))
  mask=np.zeros(len(tf),dtype=bool);mask[order]=keep
  return mask,reason
 def parse(self,text):
  from careermatch_wp1.resume_parser import process_resume_text
  return process_resume_text(text,as_of='2026-12-14')
 def parse_file(self,path):
  from careermatch_wp1.resume_parser import process_resume_file
  return process_resume_file(path,as_of='2026-12-14')
