"""MCP protocol tests with isolated files/database and mocked Auth/GitHub."""
import base64
import json
import sqlite3
from contextlib import contextmanager,asynccontextmanager

import fitz
import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
import study_mcp
from library import install as install_library
from notes import install as install_notes

@pytest.fixture
def mcp_client(tmp_path,monkeypatch):
    private=tmp_path/'data/private';private.mkdir(parents=True)
    pdf=fitz.open();p=pdf.new_page();p.insert_text((70,70),'Study isolated PDF');pdf.new_page();pdf.save(private/'paper.pdf');pdf.close()
    (private/'blob.bin').write_bytes(b'0123456789'*10000)
    item={'id':'private-ctf','track':'ctf','title':'RSA topic','description':'RSA isolated source','solution':'private solution','visibility':'owner','owner_user_id':'1','readiness':'blocked','series':{'id':'crypto'},'blockers':['missing service'],'assets':[{'name':'paper','path':'paper.pdf','visibility':'public'},{'name':'blob','path':'blob.bin','visibility':'owner'}]}
    (private/'ctf.json').write_text(json.dumps([item]));(private/'gsat.json').write_text(json.dumps([{**item,'id':'public-paper','track':'gsat','visibility':'public','solution':'','assets':item['assets']}]))
    (private/'notes-config.json').write_text(json.dumps({'owner_user_id':'1','repo':'test/vault','folder':'notes','branch':'main'}))
    import notes
    from notes_vault import Vault
    def github(endpoint,method='GET',payload=None):
        assert method=='GET'
        if '/git/ref/' in endpoint:return {'object':{'sha':'b'*40}}
        return {'tree':[], 'truncated':False}
    monkeypatch.setattr(notes,'github',github)
    monkeypatch.setattr(Vault,'git_records',lambda v,head,tree: ([{'name':'memo.md','content':'RSA memo','sha':'a'*40,'updated':''}],[]))
    @contextmanager
    def db():
        c=sqlite3.connect(tmp_path/'study.db');c.row_factory=sqlite3.Row
        try:yield c;c.commit()
        except Exception:c.rollback();raise
        finally:c.close()
    with db() as c:
        c.executescript('CREATE TABLE question_versions(id TEXT,source_id TEXT,content TEXT,active INTEGER); CREATE TABLE attempts(id TEXT,user_id TEXT);CREATE TABLE sessions(id TEXT,user_id TEXT);CREATE TABLE drafts(session_id TEXT,updated REAL);')
        q={'id':'q1','source_id':'s1','version':'v1','subject':'APCS','concept':'RSA','year':114,'exam':0,'number':'1','body':'RSA source question','answer':'source answer','status':'disputed','issue':'check source','images':[],'answer_images':[],'source':'test source','source_path':'SECRET_PATH'}
        c.execute('INSERT INTO question_versions VALUES(?,?,?,1)',('q1','s1',json.dumps(q)))
    def user(authorization:str=Header(default='')):
        if not authorization.startswith('Bearer web-'):raise HTTPException(401)
        return authorization[11:]
    async def authenticate(token):
        if token not in ('one','two','read','write'):raise HTTPException(401,'invalid')
        return {'sub':'2' if token=='two' else '1','scope': 'study:summary:write' if token=='write' else 'study:read' if token=='read' else 'study:read study:summary:write'}
    monkeypatch.setattr(study_mcp,'authenticate',authenticate)
    app=FastAPI();lib=install_library(app,db,user,tmp_path);ns=install_notes(app,user,tmp_path)
    def question(c,id):
        r=c.execute('SELECT content FROM question_versions WHERE id=?',(id,)).fetchone()
        if not r:raise HTTPException(404)
        return json.loads(r[0])
    mcp=study_mcp.install(app,db,user,tmp_path,lambda r:json.loads(r['content']),question,lib,ns,lambda owner:{'user':owner,'unique':0})
    @asynccontextmanager
    async def lifespan(app):
        async with mcp.session_manager.run():yield
    app.router.lifespan_context=lifespan
    with TestClient(app) as client:
        client.store=db
        yield client

def rpc(c,method,params=None,token='one'):
    return c.post('/study/mcp/',headers={'Authorization':'Bearer '+token,'Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-11-25'},json={'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})

def call(c,name,args=None,token='one'):
    r=rpc(c,'tools/call',{'name':name,'arguments':args or {}},token)
    assert r.status_code==200,r.text
    return r.json()['result']

def data(r):
    assert not r.get('isError'),r
    return r['structuredContent']

def test_protocol_catalog_and_auth(mcp_client):
    c=mcp_client
    assert c.post('/study/mcp/',json={}).status_code==401
    assert rpc(c,'tools/list',token='revoked').status_code==401
    init=rpc(c,'initialize',{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'test','version':'1'}})
    assert init.status_code==200
    tools=rpc(c,'tools/list').json()['result']['tools']
    assert len(tools)==8
    assert [t['name'] for t in tools if not t['annotations']['readOnlyHint']]==['save_learning_summary']
    catalog=data(call(c,'list_catalog',token='two'))
    assert catalog['library']=={'gsat':1,'ctf':0}
    assert data(call(c,'search',{'kind':'ctf'},'two'))['items']==[]
    assert call(c,'read_content',{'kind':'ctf','id':'private-ctf'},'two')['isError']
    assert call(c,'read_attachment',{'id':'public-paper','index':1},'two')['isError']
    assert call(c,'read_content',{'kind':'note','id':'memo.md'},'two')['isError']

def test_sources_files_and_pure_reads(mcp_client):
    c=mcp_client
    q=data(call(c,'read_content',{'kind':'question','id':'q1'}))
    assert q['answer']=='source answer' and q['status']=='disputed' and 'source_path' not in q
    item=data(call(c,'read_content',{'kind':'ctf','id':'private-ctf'}))
    assert item['solution']['text']=='private solution' and item['readiness']=='blocked'
    assert data(call(c,'search',{'kind':'ctf','series':'crypto'}))['total']==1
    assert data(call(c,'search',{'kind':'ctf','series':'web'}))['total']==0
    assert call(c,'read_image',{'kind':'attachment','id':'private-ctf','index':1})['isError']
    assert data(call(c,'read_content',{'kind':'note','id':'memo.md','limit':3}))['text']=='RSA'
    assert data(call(c,'read_pdf_page',{'id':'public-paper','index':0,'page':1}))['text'].strip()=='Study isolated PDF'
    assert data(call(c,'read_pdf_page',{'id':'public-paper','index':0,'page':2}))['needs_image']
    assert call(c,'read_pdf_page',{'id':'public-paper','index':0,'page':3})['isError']
    img=call(c,'read_image',{'kind':'pdf','id':'public-paper','index':0,'page':1})
    assert img['content'][0]['type']=='image'
    first=data(call(c,'read_attachment',{'id':'private-ctf','index':1,'length':65536}))
    assert len(base64.b64decode(first['base64']))==65536 and first['next_offset']==65536
    assert call(c,'read_attachment',{'id':'private-ctf','index':1,'length':65537})['isError']
    with c.store() as db:assert db.execute('SELECT count(*) FROM library_progress').fetchone()[0]==0

def test_summary_retry_scope_and_isolation(mcp_client):
    c=mcp_client;args={'title':'RSA','content':'Learned RSA','concepts':['RSA'],'sources':['q1'],'idempotency_key':'lesson-1'}
    assert call(c,'save_learning_summary',args,'read')['isError']
    saved=data(call(c,'save_learning_summary',args,'write'));assert saved['saved']
    assert data(call(c,'save_learning_summary',args))['id']==saved['id']
    assert call(c,'save_learning_summary',{**args,'content':'changed'})['isError']
    assert data(call(c,'read_learning_records'))['total']==1
    assert data(call(c,'read_learning_records',token='two'))['total']==0
    assert call(c,'read_content',{'kind':'summary','id':saved['id']},'two')['isError']
    assert c.get('/study/api/learning-summaries',headers={'Authorization':'Bearer web-1'}).json()['total']==1
    assert c.get('/study/api/learning-summaries',headers={'Authorization':'Bearer web-2'}).json()['total']==0

def test_actual_authentication_uses_bound_service_proof(monkeypatch):
    import asyncio,time
    from jose import jwt
    secret='isolated-service-secret'
    monkeypatch.setenv('JWT_SECRET_KEY',secret)
    monkeypatch.setenv('AUTH_SERVICE_URL','http://127.0.0.1:615')
    class Client:
        def __init__(self,**kw):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,json,headers):
            assert url=='http://127.0.0.1:615/oauth/introspect-study'
            proof=jwt.decode(headers['Authorization'][7:],secret,algorithms=['HS256'],audience='study-introspection')
            assert proof['token_hash']==__import__('hashlib').sha256(json['token'].encode()).hexdigest()
            assert proof['exp']-proof['iat']==30
            import httpx
            return httpx.Response(200,json={'active':True,'sub':'1','scope':'study:read','resource':study_mcp.RESOURCE})
    monkeypatch.setattr(study_mcp.httpx,'AsyncClient',Client)
    assert asyncio.run(study_mcp.authenticate('isolated-token'))['sub']=='1'
    monkeypatch.setenv('AUTH_SERVICE_URL','https://external.example')
    with pytest.raises(HTTPException):asyncio.run(study_mcp.authenticate('isolated-token'))


from test_api import client

def test_canonical_endpoint_has_no_redirect(client,monkeypatch):
    async def authenticate(token):
        return {'sub':'123','scope':'study:read'}
    monkeypatch.setattr(study_mcp,'authenticate',authenticate)
    r=client.post('/study/mcp',follow_redirects=False,headers={'Authorization':'Bearer isolated','Accept':'application/json, text/event-stream'},json={'jsonrpc':'2.0','id':1,'method':'tools/list'})
    assert r.status_code==200,r.text
    assert r.headers['cache-control']=='no-store'
    assert len(r.json()['result']['tools'])==8
    r=client.post('/study/mcp',follow_redirects=False,json={})
    assert r.status_code==401 and study_mcp.METADATA in r.headers['www-authenticate']
