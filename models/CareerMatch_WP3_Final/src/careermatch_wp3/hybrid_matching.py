"""One missing-component-aware weighted fusion implementation."""
import numpy as np
COMPONENTS=('semantic','skill','experience','education')
def validate_weights(weights):
 if set(weights)!=set(COMPONENTS):raise ValueError('Weights must name exactly the four matching components')
 if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not np.isfinite(v) or v<0 for v in weights.values()) or sum(weights.values())<=0:raise ValueError('Weights must be finite, nonnegative, with a positive sum')
 return {k:float(v)/sum(weights.values()) for k,v in weights.items()}
def fuse(components,weights):
 w=validate_weights(weights);arrays=np.broadcast_arrays(*[np.asarray(components[k],dtype=float) for k in COMPONENTS]);den=np.zeros_like(arrays[0]);num=np.zeros_like(arrays[0])
 for k,a in zip(COMPONENTS,arrays):
  if np.isinf(a).any():raise ValueError('Infinite component score')
  finite=np.isfinite(a);den+=finite*w[k];num+=np.where(finite,a,0.)*w[k]
 return np.divide(num,den,out=np.full_like(num,np.nan),where=den>0)
def contributions(components,weights):
 w=validate_weights(weights);available={k:v for k,v in components.items() if v is not None and np.isfinite(v) and w[k]>0};den=sum(w[k] for k in available)
 effective={k:w[k]/den if k in available and den>0 else 0. for k in COMPONENTS}
 contrib={k:float(components[k])*effective[k] if k in available else None if components[k] is None else 0. for k in COMPONENTS}
 score=sum(v for v in contrib.values() if v is not None) if den else None
 return score,effective,contrib
