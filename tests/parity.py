import sys,json,time,hashlib
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from integration.runtime import load
t=time.perf_counter()
e,c=load()
rows={'load_seconds':time.perf_counter()-t,'cases':{}}
for file in ['resume','low','out_of_domain_resume',None]:
    text=Path('demo/'+file+'.txt').read_text() if file else 'Welcome'
    x=e.recommend(text)
    frame=e.adapter.score(text)
    x.pop('latency_sec')
    def fingerprint(obj):
        return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False).encode()).hexdigest()
    rows['cases'][str(file)]={'WP3':fingerprint(x),'WP2':fingerprint(list(zip(frame.job_id.tolist(),frame.tfidf_score.tolist()))),'jobs':[j['job_id'] for j in x['recommendations']],'status':x['status'],'config':x['configuration_id']}
print(json.dumps(rows,indent=2))

