from pathlib import Path
import csv, sys, json, hashlib, importlib.metadata as md

ROOT = Path(__file__).resolve().parents[1]
W2 = ROOT/'models/CareerMatch_WP2'
W3 = ROOT/'models/CareerMatch_WP3_Final'
PINS = {W2:'faa64865d80cb16a73d98ec77723c43d1014fbe6bebd61108fe12d791da6978d',
        W3:'f0136775ea571b4a8527cb0b01c8fa2b937aa1417500d61f98aa92b30de32d1a'}

def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def verify(root, pin):
    manifest = root/'release_manifest.json'
    if digest(manifest)!=pin:
        raise RuntimeError('manifest '+root.name)
    files = json.loads(manifest.read_bytes())['files']
    known = {x['path'] for x in files}
    for path in root.rglob('*.py'):
        if path.relative_to(root).as_posix() not in known:
            raise RuntimeError('extra source')
    for item in files:
        p = root/item['path']
        if not p.is_file() or p.stat().st_size!=item['bytes'] or digest(p)!=item['sha256']:
            raise RuntimeError('artifact '+item['path'])

def check_ids(ids, expected):
    if ids!=expected or len(ids)!=len(set(ids)):
        raise RuntimeError('catalog alignment')

def load():
    from verify_runtime import verify_all
    verify_all()
    for line in (W3/'requirements-lock.txt').read_text().splitlines():
        if '==' in line:
            name,version=line.split('==')
            if md.version(name)!=version:
                raise RuntimeError('dependency '+name)
    sys.path.insert(0,str(W3/'src'))
    from careermatch_wp3.career_match import CareerMatch
    engine=CareerMatch(W2,W3)
    if engine.configuration_id!='dbb920c2de4b68651006':
        raise RuntimeError('configuration')
    with (W2/'artifacts/jobs.csv').open(encoding='utf8',newline='') as f:
        jobs=list(csv.DictReader(f))
    check_ids([j['job_id'] for j in jobs],engine.ids)
    return engine,{j['job_id']:j['job_document'] for j in jobs}
