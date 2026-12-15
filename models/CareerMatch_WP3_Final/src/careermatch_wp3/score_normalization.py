"""Training-only empirical CDFs; cosine raw values remain separately available."""
import numpy as np
def fit_reference(values):
 a=np.asarray(values,dtype=float);a=np.sort(np.round(a[np.isfinite(a)],12))
 if not len(a):raise ValueError('No finite development values for normalization')
 return np.round(np.quantile(a,np.linspace(0,1,1001)),12).tolist()
def normalize(values,name,config):
 a=np.asarray(values,dtype=float);kind=config['method']
 if kind=='identity':return a.copy()
 if kind!='train_ecdf':raise ValueError('Unknown score normalization method')
 decimals=config.get('round_decimals',12);a=np.round(a,decimals)
 ref=np.round(np.asarray(config['references'][name],dtype=float),decimals)
 result=np.searchsorted(ref,a,side='right')/len(ref);return np.where(np.isfinite(a),result,np.nan)
