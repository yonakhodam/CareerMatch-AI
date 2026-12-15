"""Only stdlib. Verify before importing any model code."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parent
PINS=['255f2f6e119c2e870fb08e2d81baf23ba5f7f997aeb9159b3b3d54ec42b7c490', '7541273b45f2808c25e618d9b1867453f5469a51b6cf735299324654d1658f77']
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def metadata():
    paths=[ROOT/'RUNTIME_ARTIFACT_MANIFEST.json',ROOT/'RUNTIME_PACKAGE_INDEX.json']
    for p,h in zip(paths,PINS):
        if digest(p)!=h:raise RuntimeError('metadata mismatch '+p.name)
    return [json.loads(p.read_bytes()) for p in paths]
def local(k):
    p=ROOT/k
    if not p.resolve().is_relative_to(ROOT) or any(t.is_symlink() or t.is_junction() for t in (p,*p.parents) if t.is_relative_to(ROOT)):
        raise RuntimeError('unsafe destination '+k)
    return p
def check(p,spec):
    return p.is_file() and p.stat().st_size==spec[0] and digest(p)==spec[1]
def verify_all(partial=False):
    m,_=metadata()
    for k,spec in {**m['source'],**m['assets']}.items():
        p=local(k)
        if partial and k in m['assets'] and not p.exists():continue
        if not check(p,spec):raise RuntimeError('missing or incompatible '+k)
    for p in (ROOT/'models').rglob('*.py'):
        if p.relative_to(ROOT).as_posix() not in m['source']:raise RuntimeError('unknown model source')
    if not partial:
        w2=ROOT/'models/CareerMatch_WP2'
        w3=ROOT/'models/CareerMatch_WP3_Final/config'
        link=json.loads((w3/'wp1_wp2_compatibility.json').read_bytes())
        for name,h in link['runtime_files'].items():
            if m['assets'].get('models/CareerMatch_WP2/'+name,m['source'].get('models/CareerMatch_WP2/'+name))[1]!=h:raise RuntimeError('binding '+name)
        if json.loads((w3/'model_metadata.json').read_bytes())['configuration_id']!=m['config']:raise RuntimeError('configuration')
        ids=[json.loads((w2/'artifacts'/k).read_bytes())["job_ids"] for k in ('job_tfidf_ids.json','job_embedding_ids.json')]
        if ids[0]!=ids[1] or ids[0]!=json.loads((w3.parent/'data/job_ids.json').read_bytes()):raise RuntimeError('ID order')
    return m['config']
if __name__=='__main__':
    try:print('VERIFIED',verify_all())
    except Exception as exc:sys.exit('VERIFY FAILED: '+str(exc))

