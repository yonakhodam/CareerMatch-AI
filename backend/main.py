import warnings, json, tempfile, subprocess, sys, time, uuid, threading, logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict
from typing import Literal
from integration.runtime import ROOT,load

class Parsed(BaseModel):
    model_config=ConfigDict(extra='allow')
    resume_text:str
    processed_text:str
    skills:list
    years_experience:float|None
    education_level:str|None

class Job(BaseModel):
    model_config=ConfigDict(extra='allow')
    job_id:str
    rank:int
    hybrid_score:float
    component_contributions:dict[str,float|None]
    skill_gap:dict

class Result(BaseModel):
    model_config=ConfigDict(extra='allow')
    status:Literal['MATCH','LOW_CONFIDENCE','NO_MATCH','INSUFFICIENT_INFORMATION']
    recommendations:list[Job]
    descriptions:dict[str,str]

engine=None
failure='loading'
lock=threading.Lock()
LIMIT=4*1024**2
TIMEOUT=18
types={'pdf':'application/pdf','docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','txt':'text/plain'}

@asynccontextmanager
async def startup(app):
    global engine,catalog,failure
    try:
        engine,catalog=load()
    except Exception as e:
        failure=str(e) if type(e)==RuntimeError else type(e).__name__
    yield

app=FastAPI(lifespan=startup,docs_url=None,redoc_url=None)
@app.middleware('http')
async def guard(req,call):
    start=time.perf_counter()
    if req.method=='POST' and (req.headers.get('x-local')!='1' or req.headers.get('origin',str(req.base_url).rstrip('/'))!=str(req.base_url).rstrip('/')):
        return JSONResponse({'detail':'origin'},403)
    try:
        r=await call(req)
    except Exception:
        r=JSONResponse({'detail':'processing failure'},500)
    rid=uuid.uuid4().hex
    ms=round(1000*(time.perf_counter()-start),1)
    r.headers.update({'X-Request-ID':rid,'Cache-Control':'no-store','Server-Timing':f'total;dur={ms}','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff'})
    if req.method=='POST':
        logging.getLogger('uvicorn.error').info('%s %s %s ms',rid,r.status_code,ms)
    return r
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost'])

@app.get('/live')
def live():return {'live':True}

@app.get('/ready')
def ready():
    if engine is None:raise HTTPException(503,failure)
    return {'configuration':engine.configuration_id,'versions':['WP1 1.0.0','WP2 3.0.0','WP3 1.0.0'],'jobs':len(catalog)}

async def body(req):
    ready()
    b=bytearray()
    async for part in req.stream():
        if len(b)+len(part)>LIMIT:raise HTTPException(413,'4 MiB')
        b.extend(part)
    if not b:raise HTTPException(422,'empty')
    return bytes(b)

def parse(data,ext):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/('resume.'+ext)
        p.write_bytes(data)
        try:
            proc=subprocess.run([sys.executable,'-B',str(ROOT/'integration/parse.py'),str(p)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=TIMEOUT)
        except subprocess.TimeoutExpired:raise HTTPException(504,'parser timeout')
        if proc.returncode:raise HTTPException(422,'invalid or inaccessible text')
        return json.loads(proc.stdout)

async def work(fn,*args):
    if not lock.acquire(False):raise HTTPException(429,'busy')
    try:return await run_in_threadpool(fn,*args)
    finally:lock.release()

@app.post('/parse/{ext}',response_model=Parsed)
async def review(ext:str,req:Request):
    if ext not in types or req.headers.get('content-type','').split(';')[0] not in (types[ext],'application/octet-stream'):
        raise HTTPException(415,'file type')
    return await work(parse,await body(req),ext)

def score(text):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always',UserWarning)
        result=engine.recommend(text)
    result['input_warnings']=[str(w.message) for w in caught if str(w.message).startswith('Very short resume')]
    return result

@app.post('/recommend',response_model=Result)
async def recommend(req:Request):
    if req.headers.get('content-type','').split(';')[0]!='text/plain':raise HTTPException(415,'text/plain')
    try:text=(await body(req)).decode('utf8')
    except UnicodeError:raise HTTPException(422,'UTF-8')
    if not text.strip() or len(text)>30000 or '\x00' in text:raise HTTPException(422,'text length')
    result=await work(score,text)
    return dict(result,descriptions={j['job_id']:catalog[j['job_id']] for j in result['recommendations']})

web=ROOT/'frontend/out'
if web.exists():app.mount('/',StaticFiles(directory=web,html=True))
