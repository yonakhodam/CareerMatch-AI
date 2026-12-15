import json,io,tempfile,hashlib
import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen.canvas import Canvas
from backend import main as api
from integration.runtime import ROOT,verify,check_ids
from research.metrics import generate

@pytest.fixture(scope='session')
def client():
    with TestClient(api.app,base_url='http://127.0.0.1',headers={'X-Local':'1','Content-Type':'text/plain'}) as c:
        assert c.get('/ready').status_code==200
        yield c

def test_health(client,monkeypatch):
    monkeypatch.setattr(api,'engine',None)
    assert client.get('/live').is_success and client.get('/ready').status_code==503
    assert client.post('/recommend',content='Skills: SQL').status_code==503

@pytest.mark.parametrize('name,status',[('resume','MATCH'),('low','LOW_CONFIDENCE'),('out_of_domain_resume','NO_MATCH'),(None,'INSUFFICIENT_INFORMATION')])
def test_direct(client,name,status):
    text=(ROOT/f'demo/{name}.txt').read_text() if name else 'Welcome'
    direct=api.engine.recommend(text)
    for i in range(2):
        r=client.post('/recommend',content=text)
        assert r.status_code==200 and r.headers['X-Request-ID'] and r.headers['Cache-Control']=='no-store'
        d=r.json()
        assert d['status']==direct['status']==status
        assert d['recommendations']==direct['recommendations']
        assert len(d['descriptions'])==d['n_returned']
        for j in d['recommendations']:
            assert abs(sum(v or 0 for v in j['component_contributions'].values())-j['hybrid_score'])<1e-10
            assert j['semantic_score'] is None
        if status=='MATCH':
            assert hashlib.sha256(json.dumps(d['recommendations'],sort_keys=True).encode()).hexdigest()==(ROOT/'demo/reference.json').read_text().strip()

def upload(c,suffix,b):
    return c.post('/parse/'+suffix,content=b,headers={'content-type':api.types[suffix]})

@pytest.mark.parametrize('ext',['txt','pdf','docx'])
def test_upload(client,ext):
    p=upload(client,ext,(ROOT/f'demo/resume.{ext}').read_bytes()).json()
    assert p['years_experience'] is None and p['education_level'] is None and 'source_file' not in p
    assert client.post('/recommend',content=p['processed_text']).json()['status']=='MATCH'

@pytest.mark.parametrize('ext,data',[('txt',b''),('txt',b'\xff'),('txt',b'%PDF-1'),('pdf',b'hello'),('pdf',b'%PDF-1.6%%EOF'),('docx',b'PK\x03\x04broken'),('txt',b'\0'),('txt',b'   ')])
def test_bad(client,ext,data):
    assert upload(client,ext,data).status_code==422

def test_scan(client):
    b=io.BytesIO()
    c=Canvas(b)
    c.rect(10,10,20,20)
    c.save()
    assert upload(client,'pdf',b.getvalue()).status_code==422

def test_bounds(client):
    assert upload(client,'txt',b'a'*(api.LIMIT+1)).status_code==413
    assert client.post('/parse/pdf',content='text').status_code==415
    assert client.post('/parse/exe',content='text').status_code==415
    assert client.post('/recommend',content='a'*30001).status_code==422
    assert client.post('/recommend',content='abc',headers={'Origin':'https://example.invalid'}).status_code==403

def test_privacy(client,tmp_path,monkeypatch,caplog):
    monkeypatch.setattr(tempfile,'tempdir',str(tmp_path))
    marker='CanaryPrivate221'
    a=upload(client,'txt',('Skills: '+marker).encode())
    b=upload(client,'txt','مهارت Python'.encode())
    assert marker in a.text and marker not in b.text+caplog.text
    assert not list(tmp_path.iterdir()) and not a.cookies
    monkeypatch.setattr(api,'TIMEOUT',0.001)
    assert upload(client,'txt',b'abc').status_code==504
    assert not list(tmp_path.iterdir())

def test_busy(client):
    with api.lock:assert client.post('/recommend',content='abc').status_code==429

def test_corrupt(tmp_path):
    p=tmp_path/'release_manifest.json'
    p.write_text(json.dumps({'files':[{'path':'weights','bytes':1,'sha256':'0'*64}]}))
    pin=hashlib.sha256(p.read_bytes()).hexdigest()
    with pytest.raises(RuntimeError):verify(tmp_path,pin)
    (tmp_path/'weights').write_bytes(b'x')
    with pytest.raises(RuntimeError):verify(tmp_path,pin)
    for ids in [['a','a'],['b','a']]:
        with pytest.raises(RuntimeError):check_ids(ids,['a','b'])

def test_metrics():
    rows=generate()
    assert len(rows)==18
    assert all(row[2]=={'test':'1416/1419','validation':'1423/1425'}[row[0]] for row in rows)
    assert rows==json.loads((ROOT/'frontend/app/metrics.json').read_bytes())

def test_pdf_page_limit(client):
    for count in (16,31):
        b=io.BytesIO()
        c=Canvas(b)
        for i in range(count):
            c.drawString(40,760,'UniquePage'+str(i))
            c.showPage()
        c.save()
        r=upload(client,'pdf',b.getvalue())
        if count==16:assert 'UniquePage15' in r.json()['resume_text']
        else:assert r.status_code==422

def test_invalid_structure(client):
    import zipfile
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as archive:archive.writestr('word/document.xml','bad')
    assert upload(client,'docx',b.getvalue()).status_code==422

def test_network_denied(client,monkeypatch):
    import socket
    def deny(*args,**kw):raise AssertionError('outbound network attempt')
    for key in ('connect','connect_ex'):monkeypatch.setattr(socket.socket,key,deny)
    monkeypatch.setattr(socket,'getaddrinfo',deny)
    assert client.post('/recommend',content=(ROOT/'demo/low.txt').read_bytes()).json()['status']=='LOW_CONFIDENCE'

def test_unknown(client):
    p=upload(client,'txt',b'Skills: qqqqq, xyzzy').json()
    assert p['education_level'] is None and p['years_experience'] is None
    r=client.post('/recommend',content=p['processed_text']).json()
    assert r['status']=='NO_MATCH' and not r['recommendations']

def test_pins(monkeypatch):
    from integration import runtime
    monkeypatch.setattr(runtime.md,'version',lambda name:'wrong')
    with pytest.raises(RuntimeError,match='dependency'):runtime.load()
