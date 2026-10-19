"""Fictional, bounded conceptual exercises. Runs only inside the sandbox."""
import base64,json
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.parse import urlparse,parse_qs
from pathlib import Path
fixture=json.loads(Path('/challenge/service.json').read_text())
f=fixture
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):self.do_GET()
    def do_GET(self):
        u=urlparse(self.path);q=parse_qs(u.query);kind=f['kind'];body='';status=200
        if u.path=='/health':body='education-ready'
        elif kind=='http':
            if u.path=='/':body='Contract: POST /dispatch ; X-Lab-Route: '+f['route']
            elif u.path!='/dispatch':status=404
            elif self.command!='POST':status=405
            elif self.headers.get('X-Lab-Route')!=f['route']:status=400
            else:body=f['flag']
        elif kind=='hidden':
            if u.path=='/':body='<h1>Fictional Museum</h1><!-- archive: /'+f['archive']+' -->'
            elif u.path=='/'+f['archive']:body=f['flag']
            else:status=404
        elif kind=='access':
            if u.path=='/':body=f'Fictional receipts: {f["record"]} owner=mentor; {f["record"]+1} owner=trainee. GET /record?id=number with X-Lab-User: trainee'
            elif u.path=='/record' and self.headers.get('X-Lab-User')=='trainee':body=f['flag'] if q.get('id')==[str(f['record'])] else 'trainee receipt: empty'
            else:status=403
        elif kind=='query':
            if u.path=='/':body='<p>row: protected=true, active=false. Choose a predicate.</p><a href="/query?op=and">protected AND active</a> <a href="/query?op=or">protected OR active</a>'
            elif u.path=='/query':body=f['flag'] if q.get('op')==['or'] else 'No matching row.'
            else:status=404
        elif kind=='session':
            if u.path=='/':body='Cookie lab_session = base64(UTF-8 JSON). Example: '+base64.b64encode(b'{"role":"guest"}').decode()+' ; resource: /session ; curator role holds receipt.'
            elif u.path=='/session':
                from http.cookies import SimpleCookie
                try:
                    c=SimpleCookie(self.headers.get('Cookie',''));role=json.loads(base64.b64decode(c['lab_session'].value,validate=True)).get('role')
                except Exception:role=None
                body=f['flag'] if role=='curator' else 'Guest view.'
            else:status=404
        data=body.encode();self.send_response(status);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.send_header('Connection','close');self.end_headers();self.wfile.write(data)
HTTPServer(('0.0.0.0',8080),Handler).serve_forever()
