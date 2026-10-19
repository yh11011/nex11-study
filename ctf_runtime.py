"""Owner-scoped, bounded runtime lifecycle over the existing fixed-image launcher."""
import atexit,json,os,queue,socket,subprocess,sys,threading,time
from pathlib import Path
from urllib.request import build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from fastapi import HTTPException

class LocalHealthRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        # A redirect is a valid local HTTP response; never follow it off sandbox.
        return None

class RuntimeManager:
    def __init__(self,root,private):
        self.root,self.private=Path(root),Path(private)
        self.sessions={}
        self.lock=threading.RLock()
        atexit.register(self.close)
    def close(self):
        with self.lock:
            for key in list(self.sessions):self._stop(key)
    def _stop(self,key):
        session=self.sessions.pop(key,None)
        if session:
            p=session['process'];p.terminate()
            try:p.wait(timeout=30)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            p.stdout.close()
    def stop(self,uid,iid):
        with self.lock:self._stop((uid,iid))
        return {'running':False}
    def status(self,uid,item):
        with self.lock:
            s=self.sessions.get((uid,item['id']))
            if not s or s['process'].poll() is not None:
                if s:self._stop((uid,item['id']))
                return {'running':False}
            healthy=self.probe(item,s['port']) and all(self.probe({'subject':'web'},port) for name,port in s['ports'].items() if name!='challenge')
            return {'running':True,'healthy':healthy,'url':('http' if item['subject'] in ('web','misc') else 'tcp')+'://127.0.0.1:'+str(s['port']),
                    'port':s['port'],'ports':s['ports'],'expires_at':s['expires_at'],
                    'connection_note':'這是伺服器的 loopback。遠端瀏覽需以既有 SSH 權限轉發相同埠；網站不公開代理題目。'}
    @staticmethod
    def probe(item,port):
        try:
            if item['subject'] in ('web','misc'):
                try:
                    with build_opener(LocalHealthRedirect).open('http://127.0.0.1:'+str(port)+'/',timeout=5) as r:return r.status<500
                except HTTPError as e:return e.code<500
            with socket.create_connection(('127.0.0.1',port),timeout=5) as s:
                s.settimeout(5)
                return bool(s.recv(256))
        except (OSError,ValueError):return False
    def start(self,uid,item,reset=False):
        if item['mode']!='service':return {'running':False,'offline':True}
        if item.get('readiness')!='ready':raise HTTPException(409,'環境尚未驗證')
        key=(uid,item['id'])
        with self.lock:
            if not reset:
                status=self.status(uid,item)
                if status.get('healthy'):return status
            # One sandbox at a time per owner; no resource amplification.
            for current in list(self.sessions):
                if current[0]==uid:self._stop(current)
            env=dict(os.environ,STUDY_LIBRARY_DIR=str(self.private))
            p=subprocess.Popen([sys.executable,str(self.root/'sandbox/run_verified.py'),item['id'],'--port','0'],cwd=self.root,env=env,
                               stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            lines=queue.Queue()
            def read():
                for line in p.stdout:
                    try:
                        data=json.loads(line)
                        if data.get('item_id')==item['id']:lines.put(data);return
                    except ValueError:pass
                lines.put(None)
            threading.Thread(target=read,daemon=True).start()
            self.sessions[key]={'process':p,'port':0,'ports':{},'expires_at':time.time()+5400}
            try:
                data=lines.get(timeout=90)
                if not data:raise RuntimeError('launcher exited')
                port=int(data['listen'].rsplit(':',1)[1])
                self.sessions[key].update(port=port,ports=data.get('ports',{}))
                deadline=time.monotonic()+90
                while time.monotonic()<deadline:
                    if p.poll() is not None:break
                    if self.status(uid,item).get('healthy'):return self.status(uid,item)
                    time.sleep(1)
                raise RuntimeError('healthcheck failed')
            except Exception as exc:
                self._stop(key)
                raise HTTPException(503,'本機 sandbox 啟動或健康檢查失敗；請查看服務驗證報告') from exc
