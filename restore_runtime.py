"""Authenticated exact allowlist with staging and exclusive destination creation."""
import sys,zipfile,tempfile,shutil,stat
from verify_runtime import ROOT,metadata,verify_all,local,check
def inspect(z,entries):
    names=set()
    for info in z.infolist():
        k=info.filename
        if (k not in entries or info.orig_filename!=k or k.casefold() in names
            or info.file_size!=entries[k][0] or info.flag_bits&1 or info.external_attr&0x400
            or stat.S_ISLNK(info.external_attr>>16) or '\\' in k or ':' in k
            or any(t in ('','.','..') for t in k.split('/'))):
            raise RuntimeError('unsafe, duplicate or unexpected member')
        names.add(k.casefold())
    if len(names)!=len(entries):raise RuntimeError('incomplete package')
def restore():
    m,index=metadata()
    verify_all(partial=True)
    package=next((d/index['name'] for d in (ROOT/'packages',ROOT,ROOT.parent) if (d/index['name']).is_file()),None)
    if not package:raise RuntimeError('Place '+index['name']+' in packages or beside restore_runtime.bat')
    if not check(package,[index['bytes'],index['sha256']]):raise RuntimeError('runtime ZIP size or SHA256 mismatch')
    with tempfile.TemporaryDirectory(dir=ROOT) as temp,zipfile.ZipFile(package) as z:
        inspect(z,m['assets'])
        staged=[]
        for k,spec in m['assets'].items():
            target=local(k)
            if target.exists():continue
            tmp=__import__('pathlib').Path(temp)/str(len(staged))
            with z.open(k) as f,tmp.open('xb') as w:shutil.copyfileobj(f,w,1024**2)
            if not check(tmp,spec):raise RuntimeError('payload mismatch '+k)
            staged.append((tmp,target))
        for tmp,target in staged:
            target.parent.mkdir(parents=True,exist_ok=True)
            with tmp.open('rb') as f,target.open('xb') as w:shutil.copyfileobj(f,w,1024**2)
    print('RESTORED',len(staged),'VERIFIED',verify_all())
if __name__=='__main__':
    try:restore()
    except Exception as exc:sys.exit('RESTORE FAILED: '+str(exc))

