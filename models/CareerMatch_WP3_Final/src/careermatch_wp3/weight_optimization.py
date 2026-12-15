"""Validation-only search; never accept Test partitions for model selection."""
import numpy as np
from .hybrid_matching import fuse
from .score_normalization import normalize
from .evaluation import ordered_indices,summarize
def optimize(components_by_source,gains,ids,normalizers,partition):
 if partition!='validation':raise ValueError('Weight optimization is allowed on Validation only')
 rows=[];best=None
 for source,components in components_by_source.items():
  for normalization in normalizers:
   transformed={k:normalize(v,k,normalization) if k in normalization.get('references',{}) else v for k,v in components.items()}
   for semantic_weight in np.round(np.linspace(0,1,21),2):
    weights={'semantic':float(semantic_weight),'skill':float(1-semantic_weight),'experience':0.,'education':0.}
    score=fuse(transformed,weights);order=ordered_indices(score,ids);summary=summarize(order,gains);name=f'{source}|{normalization["method"]}|retrieval{semantic_weight:.2f}'
    row={'variant':name,'semantic_source':source,'normalization':normalization['method'],**weights,**summary};rows.append(row)
    key=(-round(summary['NDCG@10'],10),sum(w>0 for w in weights.values()),normalization['method']!='identity',source!='wp2_tfidf',float(semantic_weight))
    if best is None or key<best['key']:best={'key':key,'weights':weights,'source':source,'normalization':normalization,'row':row}
 return best,rows
