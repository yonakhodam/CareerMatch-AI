"""Cross-Encoder cache identity and strict score validation."""
import hashlib,json
from pathlib import Path
import numpy as np
SCHEMA_VERSION=2
def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def cache_signature(*,dataset_fingerprint,candidate_id,raw_text,processed_query,job_ids,job_documents,model_identity,tokenizer_identity,token_budgets,ranking_config,preprocessing_version,code_version):
    if len(job_ids)!=len(job_documents):raise ValueError('Job IDs and documents differ in length')
    return {'schema_version':SCHEMA_VERSION,'dataset_fingerprint':dataset_fingerprint,'candidate_id':str(candidate_id),'raw_text_sha256':digest(raw_text),'processed_query_sha256':digest(processed_query),
            'job_ids':list(map(str,job_ids)),'job_documents_sha256':[digest(t) for t in job_documents],'model_identity':model_identity,'tokenizer_identity':tokenizer_identity,'token_budgets':token_budgets,'ranking_config':ranking_config,'preprocessing_version':preprocessing_version,'code_version':code_version}
def load_cache(path,signature):
    path=Path(path)
    if not path.exists():return None
    try:
        with np.load(path,allow_pickle=False) as data:
            if str(data['signature'].item())!=digest(signature):return None
            scores=data['scores']
            if scores.shape!=(len(signature['job_ids']),) or not np.isfinite(scores).all():return None
            return scores
    except (ValueError,OSError,KeyError):return None
def save_cache(path,signature,scores):
    scores=np.asarray(scores,dtype='float64')
    if scores.shape!=(len(signature['job_ids']),) or not np.isfinite(scores).all():raise ValueError('Invalid cached score vector')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('wb') as f:np.savez_compressed(f,signature=digest(signature),scores=scores)
