import time,threading,webbrowser,sys,urllib.request,urllib.error,uvicorn
url='http://127.0.0.1:8765'
def open_ready():
    for _ in range(120):
        try:
            with urllib.request.urlopen(url+'/ready',timeout=2) as r:
                if b'dbb920c2de4b68651006' in r.read():
                    print('Ready',url,flush=True)
                    if '--headless' not in sys.argv:webbrowser.open(url)
                    return
        except urllib.error.HTTPError as error:
            print('Readiness failed',error.read(),flush=True)
            return
        except OSError:time.sleep(1)
    print('Startup timeout. Check /ready')
if __name__=='__main__':
    threading.Thread(target=open_ready,daemon=True).start()
    uvicorn.run('backend.main:app',host='127.0.0.1',port=8765,access_log=False,proxy_headers=False)
