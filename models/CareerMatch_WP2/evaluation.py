"""Observed-positive ranking agreement, never unbiased relevance accuracy."""
import numpy as np

def metrics_matrix(order,gains,ks=(5,10,20),depth=50):
    order=np.asarray(order)[:,:depth];n,d=order.shape
    if d<max(ks):raise ValueError('Ranking depth smaller than metric K')
    g=np.take_along_axis(gains,order,axis=1).astype('float64');rel=g>0;nrel=(gains>0).sum(axis=1)
    discount=1/np.log2(np.arange(2,d+2));dcg=np.cumsum((2**g-1)*discount,axis=1)
    ideal=-np.sort(-gains,axis=1)[:,:d];idcg=np.cumsum((2**ideal-1)*discount,axis=1);hits=np.cumsum(rel,axis=1)
    out={}
    for k in ks:
        out[f'Hit@{k}']=(hits[:,k-1]>0).astype(float);out[f'Precision@{k}']=hits[:,k-1]/k
        out[f'Recall@{k}']=np.divide(hits[:,k-1],nrel,out=np.zeros(n),where=nrel>0)
        out[f'NDCG@{k}']=np.divide(dcg[:,k-1],idcg[:,k-1],out=np.zeros(n),where=idcg[:,k-1]>0)
    first=np.where(rel.any(axis=1),rel.argmax(axis=1)+1,0)
    out[f'MRR@{d}']=np.where(first>0,1/np.maximum(first,1),0.)
    return out

def summarize(order,gains,ks=(5,10,20),depth=50):
    observed=(gains>0).any(axis=1);order=order[observed];gains=gains[observed]
    if not len(order):return {'n_evaluated':0,'n_without_observed_positive':int((~observed).sum())}
    out={k:float(v.mean()) for k,v in metrics_matrix(order,gains,ks,depth).items()}
    selected=np.take_along_axis(gains,order[:,:100],axis=1)>0
    out.update(CandidateRecall_100=float(np.mean(selected.sum(axis=1)/(gains>0).sum(axis=1))),CandidateHit_100=float(selected.any(axis=1).mean()),n_evaluated=len(order),n_without_observed_positive=int((~observed).sum()),n_jobs=gains.shape[1],ranking_depth=depth)
    return out

def clustered_interval(values,groups,seed=42,replicates=500):
    groups=np.asarray(groups);values=np.asarray(values);unique=np.unique(groups);rng=np.random.default_rng(seed)
    sums=np.array([values[groups==g].sum() for g in unique]);sizes=np.array([(groups==g).sum() for g in unique]);samples=rng.integers(0,len(unique),(replicates,len(unique)))
    means=sums[samples].sum(axis=1)/sizes[samples].sum(axis=1)
    return np.quantile(means,[.025,.975]).tolist()
