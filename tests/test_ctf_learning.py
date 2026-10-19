"""Learning API contracts use temporary fixtures and DB; never starts Docker."""
import base64,hashlib,json,sqlite3
from contextlib import contextmanager
from pathlib import Path
import pytest
from fastapi import FastAPI,Header,HTTPException
from fastapi.testclient import TestClient
from ctf_path import ROWS,curriculum
from ctf_education import IDS,generate
from library import install

@pytest.fixture
def learning_client(tmp_path,monkeypatch):
    private=tmp_path/'data/private';private.mkdir(parents=True)
    monkeypatch.setenv('STUDY_LIBRARY_DIR',str(private))
    originals=[]
    for pos,(_,iid,_) in enumerate(ROWS,1):
        if iid in IDS:
            generate(private,iid)
        else:
            fixture=private/(iid+'.txt');fixture.write_text('fictional fixture')
            originals.append(curriculum({'id':iid,'track':'ctf','title':iid,'subject':'crypto','year':2026,'visibility':'owner','owner_user_id':'1','description':'Isolated educational test fixture','mode':'offline','assets':[{'name':fixture.name,'path':fixture.name,'visibility':'owner','sha256':hashlib.sha256(fixture.read_bytes()).hexdigest()}],'flag_hashes':[hashlib.sha256(b'study{fixture}').hexdigest()],'solution':'Teacher-only fixture explanation','difficulty':{'rank':2},'readiness':'ready'},pos))
    (private/'ctf.json').write_text(json.dumps(originals))
    @contextmanager
    def db():
        c=sqlite3.connect(tmp_path/'isolated.db');c.row_factory=sqlite3.Row
        try:
            with c:yield c
        finally:c.close()
    def user(authorization:str=Header(default='')):
        if not authorization:raise HTTPException(401)
        return authorization.removeprefix('Bearer ')
    app=FastAPI();access=install(app,db,user,tmp_path)
    with TestClient(app) as client:
        client.private=private;client.db=db;client.learning=access['learning']
        yield client

H={'Authorization':'Bearer 1'}
def fetch(c,iid):return c.get('/study/api/library/'+iid,headers=H).json()
def post(c,iid,action,body=None):return c.post('/study/api/'+action.format(iid=iid),headers=H,json=body)
def correct(c,iid):
    manifest=json.loads((c.private/'education'/iid/'manifest.json').read_text())
    return manifest['solution'].rsplit('教師驗證旗標：',1)[1]

def test_path_order_access_and_no_spoilers(learning_client):
    c=learning_client
    assert c.get('/study/api/ctf/path').status_code==401
    assert c.get('/study/api/ctf/path',headers={'Authorization':'Bearer 2'}).json()['nodes']==[]
    nodes=c.get('/study/api/ctf/path',headers=H).json()['nodes']
    assert len(nodes)==40
    assert [n['item']['id'] for n in nodes]==[r[1] for r in ROWS]
    assert [n['position'] for n in nodes]==list(range(1,41))
    assert len({n['stage'] for n in nodes})==9
    for i,n in enumerate(nodes):
        assert n['next_id']==(ROWS[i+1][1] if i<39 else None)
        assert not {'hints','solution','flag_hashes','learning_card','source_path'} & n['item'].keys()
    assert len(c.get('/study/api/library?track=ctf',headers=H).json())==40

def test_progress_hints_solution_records_and_no_self_mastery(learning_client):
    c=learning_client;iid='edu-encoding-relay'
    assert fetch(c,iid)['learning']['status']=='unsolved'
    assert post(c,iid,'ctf/{iid}/start').status_code==200
    assert fetch(c,iid)['learning']['status']=='in_progress'
    for n in (1,3,2):assert post(c,iid,f'ctf/{{iid}}/hints/{n}').status_code==200
    assert post(c,iid,'ctf/{iid}/hints/4').status_code==404
    assert fetch(c,iid)['learning']['hint_level']==3
    assert post(c,iid,'library/{iid}/flag',{'flag':'bad'}).json()=={'correct':False}
    assert post(c,iid,'library/{iid}/flag',{'flag':correct(c,iid)}).json()['correct']
    assert fetch(c,iid)['learning']['status']=='assisted'
    assert fetch(c,iid)['learning_card']['Core Concept']
    assert post(c,iid,'library/{iid}/solution').status_code==200
    assert fetch(c,iid)['learning']['status']=='revealed'
    c.put('/study/api/library/'+iid+'/progress',headers=H,json={'status':'new','note':'retained','minutes':4})
    assert fetch(c,iid)['learning']['status']=='revealed'
    events=c.get('/study/api/ctf/'+iid+'/records',headers=H).json()['events']
    assert [e['event'] for e in events]==['start','hint','hint','hint','incorrect','correct','solution']
    assert not any('flag' in e['detail'] for e in events)
    assert c.get('/study/api/ctf/'+iid+'/records',headers={'Authorization':'Bearer 2'}).status_code==404
    assert c.get('/study/api/library/'+iid,headers=H).json()['progress']['note']=='retained'

def test_reinforcement_fresh_material_and_mastery(learning_client):
    c=learning_client;iid='edu-encoding-relay'
    assert post(c,iid,'ctf/{iid}/reinforcement').status_code==409
    post(c,iid,'library/{iid}/solution')
    practice=post(c,iid,'ctf/{iid}/reinforcement').json();pid=practice['id']
    assert pid!=iid
    assert practice['concept']==fetch(c,iid)['concept']
    assert practice['difficulty']==fetch(c,iid)['difficulty']
    assert practice['assets'][0]['name']!=fetch(c,iid)['assets'][0]['name']
    assert correct(c,pid)!=correct(c,iid)
    assert post(c,iid,'ctf/{iid}/reinforcement').json()['id']==pid
    # Merely solving the revealed original again cannot confer mastery.
    post(c,iid,'library/{iid}/flag',{'flag':correct(c,iid)})
    assert fetch(c,iid)['learning']['status']=='revealed'
    post(c,pid,'library/{iid}/flag',{'flag':correct(c,pid)})
    assert fetch(c,iid)['learning']['status']=='mastered'

def test_help_on_reinforcement_prevents_mastery(learning_client):
    c=learning_client;iid='edu-xor-101'
    post(c,iid,'library/{iid}/solution');pid=post(c,iid,'ctf/{iid}/reinforcement').json()['id']
    post(c,pid,'ctf/{iid}/hints/1');post(c,pid,'library/{iid}/flag',{'flag':correct(c,pid)})
    assert fetch(c,iid)['learning']['status']=='revealed'

def test_fixture_answers_derived_without_teacher_solution(learning_client):
    import io,zipfile,math
    c=learning_client
    for iid in IDS:
        m=json.loads((c.private/'education'/iid/'manifest.json').read_text())
        folder=c.private/m['source_path']
        assets=[c.private/a['path'] for a in m['assets']]
        for a in m['assets']:assert hashlib.sha256((c.private/a['path']).read_bytes()).hexdigest()==a['sha256']
        if iid=='edu-encoding-relay':answer=base64.b64decode(bytes.fromhex(assets[0].read_text())).decode()
        elif iid=='edu-file-triage-101':
            with zipfile.ZipFile(assets[0]) as z:answer=z.read(next(n for n in z.namelist() if n.endswith('/receipt.txt'))).decode()
        elif iid=='edu-xor-101':
            p=json.loads(assets[0].read_text());answer=bytes(b^p['key'] for b in bytes.fromhex(p['ciphertext_hex'])).decode()
        elif iid.startswith('edu-rsa'):
            p=json.loads(assets[0].read_text());prime=p.get('p') or math.gcd(p['n1'],p['n2']);n=prime*p['q'] if 'q' in p else p['n1'];d=pow(p['e'],-1,(prime-1)*(n//prime-1));v=pow(p.get('ct',p.get('ct1')),d,n);answer=v.to_bytes((v.bit_length()+7)//8,'big').decode();assert pow(v,p['e'],n)==p.get('ct',p.get('ct1'))
        elif iid=='edu-stack-layout-101':
            p=json.loads(assets[0].read_text());answer='study{'+str(p['marker_offset'])+'_'+p['target_marker'].to_bytes(4,'little').hex()+'}'
        elif iid=='edu-qualification-mini-ctf-1':
            web=assets[0].read_text().split('X-Lab-Receipt: ')[1].splitlines()[0];p=json.loads(assets[1].read_text());crypto=bytes(b^p['key'] for b in bytes.fromhex(p['ciphertext_hex'])).decode()
            with zipfile.ZipFile(assets[2]) as z:forensics=z.read(z.namelist()[0]).decode()
            answer='study{'+'_'.join([web,crypto,forensics])+'}'
        else:answer=json.loads((folder/'service.json').read_text())['flag']
        assert hashlib.sha256(answer.encode()).hexdigest() in m['flag_hashes']

def test_checksum_failure_cannot_stay_ready(learning_client):
    c=learning_client;iid='edu-encoding-relay'
    m=json.loads((c.private/'education'/iid/'manifest.json').read_text())
    (c.private/m['assets'][0]['path']).write_bytes(b'changed fixture')
    assert fetch(c,iid)['readiness']=='blocked'
    assert post(c,iid,'ctf/{iid}/start').status_code==409
    assert post(c,iid,'library/{iid}/flag',{'flag':correct(c,iid)}).status_code==409

def test_repeat_help_reinforcement_gets_fresh_attempt(learning_client):
    c=learning_client;iid='edu-encoding-relay'
    post(c,iid,'library/{iid}/solution')
    first=post(c,iid,'ctf/{iid}/reinforcement').json()['id']
    post(c,first,'ctf/{iid}/hints/1')
    second=post(c,iid,'ctf/{iid}/reinforcement').json()['id']
    assert second!=first
    assert fetch(c,first)['learning']['hint_level']==1
    post(c,second,'library/{iid}/flag',{'flag':correct(c,second)})
    assert fetch(c,iid)['learning']['status']=='mastered'

def test_healthcheck_never_follows_external_redirect():
    from http.server import BaseHTTPRequestHandler,HTTPServer
    import threading
    from ctf_runtime import RuntimeManager
    seen=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302);self.send_header('Location','http://invalid.example/never-visit');self.end_headers()
    server=HTTPServer(('127.0.0.1',0),Handler)
    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    try:
        assert RuntimeManager.probe({'subject':'web'},server.server_port)
        assert seen==['/']
    finally:server.shutdown();server.server_close();t.join()
