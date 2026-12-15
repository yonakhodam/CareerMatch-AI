"""Production build E2E, run from root with port 8765 free."""
from pathlib import Path
import subprocess,sys,time,json,tempfile,urllib.request,statistics,psutil
from playwright.sync_api import sync_playwright
sys.path.insert(0,'.')
from integration.runtime import load
url='http://127.0.0.1:8765'
demo=Path('demo')
shots="--shots" in sys.argv
record='--record' in sys.argv
def get(path,body=None):
    req=urllib.request.Request(url+path,data=body,headers={'X-Local':'1','Content-Type':'text/plain'})
    with urllib.request.urlopen(req,timeout=30) as res:return json.load(res)
def run():
    for _ in range(600):
        if server.poll() is not None:raise RuntimeError('port or startup failure')
        try:
            if get('/ready')['jobs']==1167:break
        except OSError:time.sleep(.25)
    else:raise RuntimeError('not ready')
    cold=time.perf_counter()-start
    print('cold',cold,flush=True)
    text=(demo/'resume.txt').read_bytes()
    get('/recommend',text)
    bench=[]
    for path in ['/recommend']*10+['/parse/txt']*3:
        t=time.perf_counter()
        get(path,text)
        bench.append((path,time.perf_counter()-t))
    for ext,mime in [('pdf','application/pdf'),('docx','application/vnd.openxmlformats-officedocument.wordprocessingml.document')]:
        for _ in range(3):
            t=time.perf_counter()
            req=urllib.request.Request(url+'/parse/'+ext,data=(demo/('resume.'+ext)).read_bytes(),headers={'X-Local':'1','Content-Type':mime})
            with urllib.request.urlopen(req,timeout=30) as f:assert json.load(f)['processing_status']=='success'
            bench.append(('/parse/'+ext,time.perf_counter()-t))
    parent=psutil.Process(server.pid)
    rss=sum(p.memory_info().rss for p in [parent]+parent.children(recursive=True))
    times=[x[1] for x in bench[:10]]
    print('warm median, p95 nearest rank, rss',statistics.median(times),max(times),rss,flush=True)
    print('measurements',json.dumps(bench),flush=True)
    if record:
        Path('reports').mkdir(exist_ok=True)
        Path('reports/performance_benchmark.csv').write_text('operation,value,unit\nstartup,'+str(cold)+',s\nrss,'+str(rss)+',bytes\n'+''.join(f'{k},{v},s\n' for k,v in bench))
    engine,_=load()
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        ctx=browser.new_context(viewport={'width':1280,'height':900},**({'record_video_dir':tmp,'record_video_size':{'width':1280,'height':900}} if record else {}))
        ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(url+'/') else route.abort())
        p=ctx.new_page()
        p.set_default_timeout(30000)
        p.on('pageerror',lambda err:print('PAGE ERROR',err,flush=True))
        def snap(n):
            print(n,flush=True)
            if record or shots:
                p.wait_for_timeout(1200)
                (demo/'screenshots').mkdir(exist_ok=True)
                p.screenshot(path=demo/'screenshots'/f'{n}.png',full_page=True)
        def click(s):p.get_by_role('button',name=s,exact=True).click()
        t=time.perf_counter()
        p.goto(url,wait_until='networkidle')
        print('frontend_seconds',time.perf_counter()-t)
        snap('home')
        p.locator('main button').first.press('Enter')
        p.locator('input[type=file]').wait_for()
        snap('upload')
        for name,ext,status in [('resume','pdf','MATCH'),('out_of_domain_resume','txt','NO_MATCH')]:
            if name!='resume':
                p.once('dialog',lambda d:d.accept())
                click('Clear')
            with p.expect_response('**/parse/*') as r:
                p.locator('input[type=file]').set_input_files(demo/f'{name}.{ext}')
            x=r.value.json()
            direct=engine.recommend(x['processed_text'])
            snap('review-'+name)
            with p.expect_response('**/recommend') as r:click('Analyze')
            actual=r.value.json()
            assert actual['status']==direct['status']==status and direct['recommendations']==actual['recommendations']
            p.get_by_role('heading',name=status,exact=False).first.wait_for()
            cards=p.locator('article')
            assert cards.count()==direct['n_returned']
            for i,j in enumerate(direct['recommendations']):
                card=cards.nth(i)
                assert card.get_attribute('data-id')==j['job_id'] and float(card.get_attribute('data-score'))==j['hybrid_score']
                assert all(k in card.inner_text() for k in j['matched_skills'])
            snap(status)
            if status=='MATCH':
                card=cards.first
                card.get_by_text('Job details',exact=True).click()
                snap('details')
                card.get_by_text('Job details',exact=True).click()
                gap=card.get_by_text('Skill gap & ranking evidence',exact=True)
                gap.click()
                gap.evaluate('e=>e.scrollIntoView()')
                snap('gap')
                card.get_by_text('Qualifications & full evidence',exact=True).click()
                details=json.loads(card.locator('details details pre').inner_text())
                assert details==direct['recommendations'][0]
                card.get_by_text('Qualifications & full evidence',exact=True).click()
                p.locator('main input').fill(direct['recommendations'][2]['job_id'])
                assert cards.count()==1 and '#3' in cards.first.inner_text()
        click('Model performance')
        assert '0.123933' in p.locator('main').inner_text() and '64/64' not in p.locator('main').inner_text()
        snap('performance')
        p.set_viewport_size({'width':390,'height':844})
        click('فارسی')
        p.wait_for_selector('html[dir=rtl]')
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        snap('mobile-fa')
        click('بازگشت')
        click('ویرایش رزومه')
        p.locator('textarea').fill((demo/'low.txt').read_text())
        p.get_by_role('button',name='بازبینی',exact=True).press('Enter')
        click('تحلیل')
        p.get_by_text('LOW_CONFIDENCE',exact=False).first.wait_for()
        assert p.locator('article').count()==3
        snap('mobile-low')
        click('ویرایش رزومه')
        p.locator('textarea').fill('Welcome')
        click('بازبینی')
        click('تحلیل')
        p.get_by_text('INSUFFICIENT_INFORMATION',exact=False).first.wait_for()
        assert p.locator('article').count()==0
        snap('insufficient')
        p2=ctx.new_page()
        p2.goto(url,wait_until='networkidle')
        assert not p2.locator('article').count()
        p2.locator('main button').first.click()
        assert p2.locator('textarea').input_value()==''
        p2.route('**/parse/*',lambda r:r.abort())
        p2.locator('textarea').fill('Skills: Java')
        p2.get_by_role('button',name='Review',exact=True).click()
        p2.locator('main [role=alert]').wait_for()
        assert not p2.locator('article').count()
        video=p.video
        ctx.close()
        if record:
            video.save_as('demo/session.webm')
            import os
            encoder=os.getenv('FFMPEG_EXE')
            if not encoder:
                import imageio_ffmpeg
                encoder=imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([encoder,'-loglevel','error','-y','-i','demo/session.webm','-pix_fmt','yuv420p','-c:v','libx264','-preset','veryfast','demo/demo_video.mp4'],check=True)
        browser.close()
    print('BROWSER PASS')
if __name__=='__main__':
    start=time.perf_counter()
    server=subprocess.Popen([sys.executable,'-B','launch.py','--headless'])
    try:run()
    finally:
        if server.poll() is None:
            for child in psutil.Process(server.pid).children(recursive=True):
                try:child.terminate()
                except psutil.NoSuchProcess:pass
            server.terminate()
        server.wait()
