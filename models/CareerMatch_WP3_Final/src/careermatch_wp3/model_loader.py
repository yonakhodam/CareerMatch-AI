"""Load signed WP3 configuration and locate explicit upstream roots."""
import hashlib,json,os
from pathlib import Path
def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def release_root(root=None):
 p=Path(root or os.environ.get('CAREERMATCH_WP3_ROOT',Path(__file__).resolve().parents[2])).resolve()
 if not (p/'config').is_dir():raise FileNotFoundError('WP3 release root missing; set CAREERMATCH_WP3_ROOT')
 return p
def upstream_root(path=None):
 if path or os.environ.get('CAREERMATCH_WP2_ROOT'):
  p=Path(path or os.environ['CAREERMATCH_WP2_ROOT']).resolve()
  if not (p/'recommender.py').is_file():raise FileNotFoundError('WP2 root must contain recommender.py and artifacts')
  return p
 for parent in [Path.cwd(),*Path.cwd().parents,release_root().parent]:
  for p in [parent,parent/'CareerMatch_WP2']:
   if (p/'recommender.py').is_file() and (p/'artifacts').is_dir():return p.resolve()
 raise FileNotFoundError('Verified WP2 release required; set CAREERMATCH_WP2_ROOT')
def read_config(name,root=None):return json.loads((release_root(root)/'config'/name).read_text(encoding='utf8'))
def configuration_id(root=None):
 root=release_root(root)
 paths=list((root/'src/careermatch_wp3').glob('*.py'))+[root/'data/job_profiles.json',root/'data/job_ids.json']+[p for p in (root/'config').glob('*.json') if p.name not in {'artifact_manifest.json','model_metadata.json'}]
 identity={p.relative_to(root).as_posix():digest(p) for p in sorted(paths)}
 return hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:20]
def verify_artifacts(root=None):
 root=release_root(root);m=json.loads((root/'config/artifact_manifest.json').read_text(encoding='utf8'))
 for name,expected in m['files'].items():
  p=(root/name).resolve()
  if not p.is_relative_to(root) or not p.is_file() or digest(p)!=expected['sha256']:raise ValueError('WP3 artifact integrity failure: '+name)
 return m
