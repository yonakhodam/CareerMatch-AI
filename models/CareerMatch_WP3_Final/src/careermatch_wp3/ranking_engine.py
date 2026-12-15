"""Deterministic ranking and independently configured candidate retrieval."""
import numpy as np
def rank(scores,job_ids,eligible=None):
 scores=np.asarray(scores,dtype=float);ids=np.asarray(job_ids,dtype=str)
 if len(ids)!=len(set(ids)) or len(scores)!=len(ids):raise ValueError('Duplicate IDs or score/ID length mismatch')
 keep=np.isfinite(scores)
 if eligible is not None:keep&=np.asarray(eligible,dtype=bool)
 indices=np.flatnonzero(keep);return indices[np.lexsort((ids[indices],-scores[indices]))]
def retrieval_mask(tfidf,job_ids,pool=None):
 if pool is None:return np.ones(len(tfidf),dtype=bool)
 if isinstance(pool,bool) or not isinstance(pool,(int,np.integer)) or pool<1:raise ValueError('candidate_pool must be a positive integer or null')
 mask=np.zeros(len(tfidf),dtype=bool);mask[rank(tfidf,job_ids)[:pool]]=True;return mask
def reciprocal_rank_fusion(a,b,k=60):
 from scipy.stats import rankdata
 return 1/(k+rankdata(-np.asarray(a),method='ordinal',axis=-1))+1/(k+rankdata(-np.asarray(b),method='ordinal',axis=-1))
