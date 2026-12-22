"""Local-only JobPilot dashboard. No live actions at startup."""
import os,sys,json,time,threading,subprocess,webbrowser,secrets,importlib.util
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from jobs import ROOT,Ledger,source,need
from local_ai import tags,SUGGESTIONS,rank
from collections import deque
BASE=Path(__file__).resolve().parent
ROOT=Path(os.getenv('JOBPILOT_ROOT',ROOT)).expanduser().resolve()
PORT=8765
HOST=f'127.0.0.1:{PORT}'
TOKEN=secrets.token_hex(24)
STOP=BASE/'.stop'
guard=threading.RLock()
history=deque(maxlen=500)
state=dict(running=False,mode='search',model='',next=0,result='Ready')
def log(msg):
    with guard:history.append(time.strftime('%H:%M:%S')+'  '+msg.strip())
def run(mode,model):
    try:
        if mode=='test':
            from jobs import Job,PROOFS
            job=Job('lever','demo','Demo','test','Junior QA Engineer','Toronto','Remote','','Browser test automation with Python, Playwright and Java.')
            selected,review=rank(model,job,{p[1]:p for p in PROOFS})
            log('Model responded. Selected facts: '+', '.join(str(p[1]) for p in selected))
        else:
            cmd=[sys.executable,'-u','jobs.py',mode,'--root',str(ROOT)]
            if mode=='apply':cmd.append('--live')
            env=dict(os.environ,JOBPILOT_MODEL=model,JOBPILOT_WEB='1',JOBPILOT_STOP=str(STOP))
            with subprocess.Popen(cmd,cwd=BASE,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as proc:
                for line in proc.stdout:log(line)
                if proc.wait():raise RuntimeError('Run failed. See activity for details.')
        result='Stopped' if STOP.exists() else 'Finished'
    except Exception as e:
        result='Failed'
        log(str(e)[:400])
    with guard:
        state.update(running=False,result=result)
        if result=='Failed':state['next']=0
        log(result)
def start(mode,model,repeat,live):
    with guard:
        need(not state['running'] and not state['next'],'Stop the existing schedule or wait for the active run.')
        need(mode in ('search','prepare','apply','check','test'),'Unknown mode')
        need(mode!='apply' or live is True,'Confirm live submission')
        need(mode!='test' or model,'Select a model first.')
        if model:need(model in tags(),'This model is unavailable in local Ollama.')
        source(ROOT);Ledger(ROOT)
        STOP.unlink(missing_ok=True)
        state.update(running=True,mode=mode,model=model,result='Working',next=int(time.time())+21600 if repeat and mode in ('search','prepare','apply') else 0)
        log('Starting '+mode+' · '+(model or 'Rules only'))
        threading.Thread(target=run,args=(mode,model),daemon=True).start()
def scheduler():
    while True:
        time.sleep(5)
        with guard:
            if state['next'] and time.time()>=state['next'] and not state['running']:
                state['next']=0
                try:start(state['mode'],state['model'],True,True)
                except Exception as e:log('Schedule stopped: '+str(e))
def snapshot():
    with guard:out=dict(state,log=list(history))
    try:
        ledger=Ledger(ROOT);source(ROOT)
        out['rows']=[dict(company=r[1],role=r[2],status=r[6],step=r[8],location=r[9],pay=r[11],url=r[4],date=r[0]) for r in reversed(ledger.rows[1:])]
    except Exception as e:out.update(rows=[],error=str(e))
    return out
def models():
    try:installed=tags();online=True
    except Exception:installed=[];online=False
    config=json.loads((BASE/'settings.json').read_text())
    return dict(models=installed,online=online,suggestions=SUGGESTIONS,boards=config['boards'],
                adapter=bool(importlib.util.find_spec('langchain_ollama')),browser=bool(importlib.util.find_spec('playwright')))
class Handler(BaseHTTPRequestHandler):
    def reply(self,obj,code=200,html=False):
        data=(obj if html else json.dumps(obj)).encode()
        self.send_response(code)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host')!=HOST:return self.reply({},403)
        if self.path=='/':return self.reply((BASE/'index.html').read_text().replace('__TOKEN__',TOKEN),html=True)
        if self.headers.get('X-JobPilot')!=TOKEN:return self.reply({},403)
        try:
            if self.path=='/state':return self.reply(snapshot())
            if self.path=='/models':return self.reply(models())
            self.reply({},404)
        except Exception as e:self.reply({'error':str(e)},400)
    def do_POST(self):
        if self.headers.get('Host')!=HOST or self.headers.get('Origin')!='http://'+HOST or self.headers.get('X-JobPilot')!=TOKEN:return self.reply({},403)
        try:
            size=int(self.headers['Content-Length']);need(0<size<2048,'Invalid request')
            data=json.loads(self.rfile.read(size))
            if self.path=='/start':start(data['mode'],data['model'],data['repeat'],data['live'])
            elif self.path=='/stop':
                with guard:
                    state['next']=0;STOP.touch();log('Repeat disabled. Stop requested at the next safe checkpoint.')
            else:return self.reply({},404)
            self.reply({'ok':True})
        except Exception as e:self.reply({'error':str(e)},400)
    def log_message(self,*args):pass
if __name__=='__main__':
    os.umask(0o077)
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    threading.Thread(target=scheduler,daemon=True).start()
    print('JobPilot • http://'+HOST,flush=True)
    if '--no-open' not in sys.argv:webbrowser.open('http://'+HOST)
    server.serve_forever()
