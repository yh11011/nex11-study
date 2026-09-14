#!/usr/bin/env python3
"""Operator CLI, never invoked by HTTP. gVisor, no network, limited resources.
Only two reviewed Python services are enabled. No upstream Dockerfile is built.
"""
import argparse,json,socketserver,subprocess,threading,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SERVICES={
 'smolder-alexandria':('web/smolder-alexandria/infra',3700,['python','app.py']),
 'oracle-down':('crypto/oracle-down/infra',21004,['socat','-T60','TCP-LISTEN:21004,bind=127.0.0.1,reuseaddr,fork','EXEC:python oracle.py,pty,echo=0']),
}
# Executed inside the sandbox, not the host. Transport uses docker exec stdin/stdout.
RELAY="""import socket,sys,select,os
s=socket.create_connection(('127.0.0.1',int(sys.argv[1])),timeout=10);s.settimeout(None)
while True:
 r,_,_=select.select([s,sys.stdin.buffer],[],[],60)
 if not r:break
 for src in r:
  data=s.recv(65536) if src is s else os.read(0,65536)
  if not data:sys.exit(0)
  if src is s:os.write(1,data)
  else:s.sendall(data)
"""
def main():
 p=argparse.ArgumentParser();p.add_argument('challenge',choices=SERVICES);p.add_argument('--port',type=int,default=18700);p.add_argument('--minutes',type=int,default=90);a=p.parse_args()
 if not 1024<=a.port<=65535 or not 1<=a.minutes<=180:p.error('port 1024–65535; duration 1–180 minutes')
 folder,port,cmd=SERVICES[a.challenge];source=(ROOT/'data/private/sources/csaw2025'/folder).resolve()
 if not source.is_dir() or any(x.is_symlink() for x in source.rglob('*')):raise SystemExit('Unsafe or missing source')
 name='study-ctf-'+uuid.uuid4().hex[:12]
 args=['docker','run','--rm','-d','--name',name,'--runtime=runsc','--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--memory=512m','--cpus=1','--pids-limit=64','--user=65534:65534','--tmpfs','/tmp:rw,noexec,nosuid,size=64m','--mount',f'type=bind,src={source},dst=/challenge,readonly','study-ctf-tools:1',*cmd]
 subprocess.run(args,check=True,stdout=subprocess.DEVNULL)
 class Proxy(socketserver.BaseRequestHandler):
  def handle(self):
   proc=subprocess.Popen(['docker','exec','-i',name,'python','-c',RELAY,str(port)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
   self.request.settimeout(65)
   def incoming():
    try:
     while data:=self.request.recv(65536):proc.stdin.write(data);proc.stdin.flush()
    except (OSError,BrokenPipeError):pass
    finally:
     try:proc.stdin.close()
     except OSError:pass
   thread=threading.Thread(target=incoming,daemon=True);thread.start()
   try:
    while data:=proc.stdout.read1(65536):self.request.sendall(data)
   except OSError:pass
   finally:proc.terminate();proc.wait(timeout=5)
 class Server(socketserver.ThreadingTCPServer):
  allow_reuse_address=True;daemon_threads=True
 try:
  with Server(('127.0.0.1',a.port),Proxy) as server:
   timer=threading.Timer(a.minutes*60,server.shutdown);timer.daemon=True;timer.start()
   print(json.dumps({'challenge':a.challenge,'container':name,'listen':f'127.0.0.1:{a.port}','runtime':'runsc','network':'none','expires_minutes':a.minutes}),flush=True)
   server.serve_forever()
 finally:subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
if __name__=='__main__':main()
