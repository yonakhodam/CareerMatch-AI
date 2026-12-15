"""Aligned ranking summaries and paired exact-query cluster uncertainty."""
import numpy as np
from .ranking_metrics import metrics_matrix
def ordered_indices(scores,ids):
 scores=np.asarray(scores);priority=np.argsort(np.argsort(np.asarray(ids,dtype=str),kind='stable'),kind='stable')
 return np.lexsort((np.broadcast_to(priority,scores.shape),-np.where(np.isfinite(scores),scores,-np.inf)),axis=-1)
def summarize(order,gains,ks=(1,3,5,10,20),depth=20):
 observed=(gains>0).any(axis=1);count=int(observed.sum())
 if not count:return {'status':'no_known_relevant','n_assigned':len(gains),'n_evaluated':0,'n_without_observed_positive':len(gains)}
 per=metrics_matrix(order[observed],gains[observed],ks,depth)
 return {'status':'observed_positive_agreement','n_assigned':len(gains),'n_evaluated':count,'n_without_observed_positive':int((~observed).sum()),'n_jobs':gains.shape[1],'ranking_depth':depth,**{k:float(v.mean()) for k,v in per.items()}}
def paired_cluster_bootstrap(a,b,groups,seed=42,draws=500):
 delta=np.asarray(a)-np.asarray(b);groups=np.asarray(groups);unique=np.unique(groups)
 if not len(unique):return {'status':'insufficient_data','interval':None}
 sums=np.array([delta[groups==g].sum() for g in unique]);sizes=np.array([(groups==g).sum() for g in unique]);rng=np.random.default_rng(seed);sample=rng.integers(0,len(unique),(draws,len(unique)));means=sums[sample].sum(axis=1)/sizes[sample].sum(axis=1)
 return {'status':'exploratory_paired_query_cluster','mean_difference':float(delta.mean()),'ci_low':float(np.quantile(means,.025)),'ci_high':float(np.quantile(means,.975)),'groups':len(unique),'draws':draws,'assumption':'Exact-query groups treated independent; related jobs/candidates may still be dependent'}
