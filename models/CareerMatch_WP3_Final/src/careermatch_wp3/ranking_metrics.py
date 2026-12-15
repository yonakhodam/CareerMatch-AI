"""Ranking agreement with explicit observed labels; unknown pairs are not negatives."""
import numpy as np
def metrics_matrix(order,gains,ks=(1,3,5,10,20),depth=20):
 order=np.asarray(order,dtype=int)[:,:depth];gains=np.asarray(gains,dtype=float);n,d=order.shape
 if d<max(ks):raise ValueError('Provide padded rankings through every requested K')
 valid=order>=0;retrieved=np.take_along_axis(gains,np.maximum(order,0),axis=1)*valid
 rel=retrieved>0;total=(gains>0).sum(axis=1);hits=np.cumsum(rel,axis=1);discount=1/np.log2(np.arange(2,d+2));dcg=np.cumsum((2**retrieved-1)*discount,axis=1)
 ideal=-np.sort(-gains,axis=1)[:,:d];idcg=np.cumsum((2**ideal-1)*discount,axis=1)
 precision=hits/np.arange(1,d+1);ap_sum=np.cumsum(precision*rel,axis=1);out={}
 for k in ks:
  out[f'Precision@{k}']=hits[:,k-1]/k;out[f'Recall@{k}']=np.divide(hits[:,k-1],total,out=np.zeros(n),where=total>0);out[f'Hit@{k}']=(hits[:,k-1]>0).astype(float)
  out[f'NDCG@{k}']=np.divide(dcg[:,k-1],idcg[:,k-1],out=np.zeros(n),where=idcg[:,k-1]>0)
  out[f'MAP@{k}']=np.divide(ap_sum[:,k-1],np.minimum(total,k),out=np.zeros(n),where=total>0)
 first=np.where(rel.any(axis=1),rel.argmax(axis=1)+1,0);out[f'MRR@{d}']=np.where(first>0,1/np.maximum(first,1),0.)
 return out
def evaluate_ranking(job_ids,relevance,k=10):
 if len(job_ids)!=len(set(job_ids)):raise ValueError('Duplicate job IDs in ranking')
 if isinstance(k,bool) or not isinstance(k,int) or k<1:raise ValueError('K must be a positive integer')
 if any(not np.isfinite(v) or v<0 or v>3 for v in relevance.values()):raise ValueError('Relevance grades must be finite in [0,3]')
 catalog=sorted(set(job_ids)|set(relevance));lookup={j:i for i,j in enumerate(catalog)}
 if not catalog:return {'n_known_relevant':0,'status':'no_known_relevant','metrics':None}
 nrel=sum(v>0 for v in relevance.values())
 if not nrel:return {'n_known_relevant':0,'status':'no_known_relevant','metrics':None}
 gains=np.array([[relevance.get(j,0) for j in catalog]],dtype=float);depth=min(k,len(catalog));order=np.full((1,max(k,len(catalog))),-1,dtype=int);order[0,:min(k,len(job_ids))]=[lookup[j] for j in job_ids[:k]]
 # Pad the catalog with unobserved slots only for requested depth > catalog size.
 if gains.shape[1]<k:gains=np.pad(gains,((0,0),(0,k-gains.shape[1])))
 return {'n_known_relevant':nrel,'status':'observed_positive_agreement','metrics':{name:float(v[0]) for name,v in metrics_matrix(order,gains,ks=(k,),depth=k).items()}}
