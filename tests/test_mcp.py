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

@pytest.fixture
def mcp_client(tmp_path,monkeypatch):
    private=tmp_path/'data/private';private.mkdir(parents=True)
    pdf=fitz.open();p=pdf.new_page();p.insert_text((70,70),'Study isolated PDF');pdf.new_page();pdf.save(private/'paper.pdf');pdf.close()
    (private/'blob.bin').write_bytes(b'0123456789'*10000)
    item={'id':'private-ctf','track':'ctf','title':'RSA topic','description':'RSA isolated source','solution':'private solution','visibility':'owner','owner_user_id':'1','readiness':'blocked','series':{'id':'crypto'},'blockers':['missing service'],'assets':[{'name':'paper','path':'paper.pdf','visibility':'public'},{'name':'blob','path':'blob.bin','visibility':'owner'}]}
    (private/'ctf.json').write_text(json.dumps([item]));(private/'gsat.json').write_text(json.dumps([{**item,'id':'public-paper','track':'gsat','visibility':'public','solution':'','assets':item['assets']}]))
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
        if token not in ('one','two','read','write','full','other-full'):raise HTTPException(401,'invalid')
        return {'sub':'2' if token in ('two','other-full') else '1','scope': 'study:read study:notes:write' if token in ('full','other-full') else 'study:summary:write' if token=='write' else 'study:read' if token=='read' else 'study:read study:summary:write'}
    monkeypatch.setattr(study_mcp,'authenticate',authenticate)
    app=FastAPI();lib=install_library(app,db,user,tmp_path)
    def question(c,id):
        r=c.execute('SELECT content FROM question_versions WHERE id=?',(id,)).fetchone()
        if not r:raise HTTPException(404)
        return json.loads(r[0])
    mcp=study_mcp.install(app,db,user,tmp_path,lambda r:json.loads(r['content']),question,lib,lambda owner:{'user':owner,'unique':0})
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
    assert len(tools)==22
    assert {t['name'] for t in tools if not t['annotations']['readOnlyHint']}=={
        'save_learning_summary', 'set_question_audit', 'create_quiz_session', 'mark_quiz_reviewed', 'create_vocab_quiz_session'
    }
    catalog=data(call(c,'list_catalog',token='two'))
    assert catalog['library']=={'gsat':1,'ctf':0,'term':0}
    assert catalog['apcs_coding']['total']==0
    assert data(call(c,'search',{'kind':'ctf'},'two'))['items']==[]
    assert call(c,'read_content',{'kind':'ctf','id':'private-ctf'},'two')['isError']
    assert call(c,'read_attachment',{'id':'public-paper','index':1},'two')['isError']

def test_sources_files_and_pure_reads(mcp_client):
    c=mcp_client
    q=data(call(c,'read_content',{'kind':'question','id':'q1'}))
    assert q['answer']=='source answer' and q['status']=='disputed' and 'source_path' not in q
    item=data(call(c,'read_content',{'kind':'ctf','id':'private-ctf'}))
    assert item['solution']['text']=='private solution' and item['readiness']=='blocked'
    assert data(call(c,'search',{'kind':'ctf','series':'crypto'}))['total']==1
    assert data(call(c,'search',{'kind':'ctf','series':'web'}))['total']==0
    assert call(c,'read_image',{'kind':'attachment','id':'private-ctf','index':1})['isError']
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
    assert len(r.json()['result']['tools'])==22
    r=client.post('/study/mcp',follow_redirects=False,json={})
    assert r.status_code==401 and study_mcp.METADATA in r.headers['www-authenticate']


def test_subdomain_mcp_discovery_and_endpoint(client, monkeypatch):
    async def authenticate(token):
        return {'sub':'123','scope':'study:read','resource':study_mcp.STUDY_SUBDOMAIN_RESOURCE}
    monkeypatch.setattr(study_mcp,'authenticate',authenticate)
    meta = client.get('/.well-known/oauth-protected-resource/mcp', headers={'Host':'study.nex11.me'})
    assert meta.status_code == 200
    assert meta.json()['resource'] == study_mcp.STUDY_SUBDOMAIN_RESOURCE
    unauth = client.post('/mcp', follow_redirects=False, headers={'Host':'study.nex11.me'}, json={})
    assert unauth.status_code == 401
    assert study_mcp.STUDY_SUBDOMAIN_METADATA in unauth.headers['www-authenticate']
    ok = client.post(
        '/mcp',
        follow_redirects=False,
        headers={
            'Host':'study.nex11.me',
            'Authorization':'Bearer sub-token',
            'Accept':'application/json, text/event-stream',
        },
        json={'jsonrpc':'2.0','id':1,'method':'tools/list'},
    )
    assert ok.status_code == 200, ok.text
    assert len(ok.json()['result']['tools']) == 22


def test_audit_search_and_batch_read(mcp_client):
    c = mcp_client
    res = data(call(c, 'search', {'kind': 'question', 'compact': True, 'audit_status': 'usable'}))
    assert res['total'] == 1
    assert res['items'][0]['id'] == 'q1'
    assert res['items'][0]['audit_status'] == 'unverified'
    assert 'excerpt' in res['items'][0]

    batch = data(call(c, 'batch_read_questions', {'ids': ['q1', 'missing-q']}))
    assert len(batch['items']) == 1
    assert batch['items'][0]['id'] == 'q1'
    assert 'source_path' not in batch['items'][0]
    assert batch['missing'] == ['missing-q']

    # Read-only token cannot mutate audit status
    assert call(c, 'set_question_audit', {'updates': [{'id': 'q1', 'audit_status': 'flagged', 'reason': 'bad'}]}, 'read')['isError']
    updated = data(call(c, 'set_question_audit', {'updates': [
        {'id': 'q1', 'audit_status': 'flagged', 'reason': 'broken image'},
        {'id': 'missing-q', 'audit_status': 'verified'},
    ]}, 'write'))
    assert len(updated['updated']) == 1 and updated['missing'] == ['missing-q']

    # Flagged question excluded when audit_status='usable'
    assert data(call(c, 'search', {'kind': 'question', 'audit_status': 'usable'}))['total'] == 0
    assert data(call(c, 'search', {'kind': 'question', 'audit_status': 'flagged'}))['total'] == 1
    assert data(call(c, 'search', {'kind': 'question', 'audit_status': 'all'}))['total'] == 1

    # Flagged question rejected by create_quiz_session
    assert call(c, 'create_quiz_session', {
        'title': 'Bad quiz', 'question_ids': ['q1'], 'idempotency_key': 'bad-1'
    })['isError']


def test_ai_quiz_lifecycle_and_isolation(mcp_client):
    c = mcp_client
    # Mark q1 verified
    data(call(c, 'set_question_audit', {'updates': [{'id': 'q1', 'audit_status': 'verified'}]}, 'write'))

    args = {
        'title': 'Morning APCS Sprint',
        'question_ids': ['q1', 'q1'],
        'idempotency_key': 'quiz-2026-12-24-main',
        'scheduled_date': '2026-12-24',
        'slot': 'main',
        'mode': 'practice',
        'time_limit_min': 15,
        'note': 'Focus on RSA basics',
    }
    assert call(c, 'create_quiz_session', args, 'read')['isError']
    created = data(call(c, 'create_quiz_session', args))
    assert created['created'] is True and created['duplicate'] is False
    assert created['count'] == 1
    assert created['url'] == f"https://study.nex11.me/#session/{created['session_id']}"

    # Idempotent retry
    dup = data(call(c, 'create_quiz_session', args))
    assert dup['duplicate'] is True and dup['session_id'] == created['session_id']

    # Different payload with same key -> error
    assert call(c, 'create_quiz_session', {**args, 'title': 'Different'})['isError']

    # List & isolation
    lst = data(call(c, 'list_custom_quizzes', {'scheduled_date': '2026-12-24', 'slot': 'main'}))
    assert lst['total'] == 1 and lst['items'][0]['id'] == created['session_id']
    assert data(call(c, 'list_custom_quizzes', token='two'))['total'] == 0

    # Report & cross-account isolation
    rep = data(call(c, 'get_session_report', {'session_id': created['session_id']}))
    assert rep['session_id'] == created['session_id']
    assert rep['summary']['total_questions'] == 1
    assert call(c, 'get_session_report', {'session_id': created['session_id']}, 'two')['isError']

    # Review & isolation
    assert call(c, 'mark_quiz_reviewed', {'session_id': created['session_id'], 'review_note': 'Good job'}, 'read')['isError']
    assert call(c, 'mark_quiz_reviewed', {'session_id': created['session_id'], 'review_note': 'Good job'}, 'two')['isError']
    rev = data(call(c, 'mark_quiz_reviewed', {'session_id': created['session_id'], 'review_note': 'Solid progress'}))
    assert rev['reviewed'] is True
    assert data(call(c, 'list_custom_quizzes', {'reviewed': True}))['total'] == 1


def test_skipped_broken_excludes_analytics_and_flags_audit(client):
    from test_api import auth
    headers = auth('1001')
    # Create a normal session with at least 1 question
    r = client.get('/study/api/catalog', headers=headers)
    assert r.status_code == 200
    subjects = [s['name'] for s in r.json()['subjects'] if s['ready'] > 0]
    if not subjects:
        pytest.skip('No ready questions in test_api fixture')
    sr = client.post('/study/api/sessions', headers=headers, json={'subject': subjects[0], 'count': 5})
    assert sr.status_code == 200, sr.text
    sid = sr.json()['id']
    sdata = client.get(f'/study/api/sessions/{sid}', headers=headers).json()
    qid = sdata['questions'][0]['id']

    # Submit skipped_broken without answer
    sub = client.post(
        f'/study/api/sessions/{sid}/attempts/{qid}',
        headers=headers,
        json={'submission_id': 'skip-broken-test-001', 'answer': [], 'skipped_broken': True, 'broken_reason': 'PDF garbled'},
    )
    assert sub.status_code == 200, sub.text
    assert sub.json()['skipped_broken'] is True

    # Analytics should exclude skipped_broken
    an = client.get('/study/api/analytics', headers=headers).json()
    assert an['auto_total'] == 0
    assert an['attempts'] == 0

    # Verify question_audits is flagged
    import app as study_app
    with study_app.db() as c:
        row = c.execute('SELECT audit_status, reason FROM question_audits WHERE question_id=?', (qid,)).fetchone()
        assert row is not None and row['audit_status'] == 'flagged' and 'garbled' in row['reason']


def test_admin_cross_account_mcp_and_vocab_dispatch(mcp_client):
    c = mcp_client
    # Seed admin role for user '1', register users '1' and '2', and seed sample vocab words
    with c.store() as db:
        db.execute("INSERT OR REPLACE INTO study_roles(user_id, role, created) VALUES('1', 'admin', 1.0)")
        db.execute("INSERT OR REPLACE INTO study_users(user_id, username, display_name, role, last_seen) VALUES('1', 'yh', 'YH', 'admin', 100.0)")
        db.execute("INSERT OR REPLACE INTO study_users(user_id, username, display_name, role, last_seen) VALUES('2', 'yy', 'YY', 'student', 100.0)")
        sample_words = [
            ('apple', 'n.', '名詞', '蘋果', '食物與飲食 01', 1),
            ('banana', 'n.', '名詞', '香蕉', '食物與飲食 01', 1),
            ('orange', 'n.', '名詞', '柳橙', '食物與飲食 01', 1),
            ('grape', 'n.', '名詞', '葡萄', '食物與飲食 01', 1),
            ('mango', 'n.', '名詞', '芒果', '食物與飲食 01', 1),
        ]
        for w, pos, pzh, mzh, grp, order in sample_words:
            db.execute(
                'INSERT INTO vocab_words(word, pos, pos_zh, meaning_zh, topic_group, group_order) VALUES(?,?,?,?,?,?)',
                (w, pos, pzh, mzh, grp, order),
            )

    # 1. Non-admin ('two' -> user '2') must be rejected with 403 on all cross-account operations
    r_users_denied = call(c, 'list_study_users', {}, 'two')
    assert r_users_denied['isError']
    assert '403' in str(r_users_denied)

    r_vocab_dispatch_denied = call(c, 'create_vocab_quiz_session', {
        'title': 'Unauthorized', 'idempotency_key': 'unauth-v1', 'target_user': '1', 'count': 3
    }, 'two')
    assert r_vocab_dispatch_denied['isError'] and '403' in str(r_vocab_dispatch_denied)

    r_vocab_all_denied = call(c, 'create_vocab_quiz_session', {
        'title': 'Unauthorized all', 'idempotency_key': 'unauth-v2', 'target_user': 'all', 'count': 3
    }, 'two')
    assert r_vocab_all_denied['isError'] and '403' in str(r_vocab_all_denied)

    r_quiz_dispatch_denied = call(c, 'create_quiz_session', {
        'title': 'Unauthorized quiz', 'question_ids': ['q1'], 'idempotency_key': 'unauth-q1', 'target_user': '1'
    }, 'two')
    assert r_quiz_dispatch_denied['isError'] and '403' in str(r_quiz_dispatch_denied)

    r_prog_denied = call(c, 'get_vocab_progress', {'target_user': '1'}, 'two')
    assert r_prog_denied['isError'] and '403' in str(r_prog_denied)

    r_rec_denied = call(c, 'read_learning_records', {'kind': 'vocab_sessions', 'target_user': '1'}, 'two')
    assert r_rec_denied['isError'] and '403' in str(r_rec_denied)

    # 2. Admin ('one' -> user '1') can list users
    users_res = data(call(c, 'list_study_users', {}, 'one'))
    assert users_res['total'] >= 2
    assert {u['user_id'] for u in users_res['users']} >= {'1', '2'}

    # 3. Admin can list vocab groups & search words
    grp_res = data(call(c, 'list_vocab_groups', {'target_user': 'yy'}, 'one'))
    assert grp_res['target_user_id'] == '2'
    assert grp_res['total_words'] == 5

    search_res = data(call(c, 'search_vocab_words', {'query': 'app', 'target_user': '2'}, 'one'))
    assert search_res['total'] == 1 and search_res['items'][0]['word'] == 'apple'

    # 4. Admin dispatches a vocab quiz to user '2' by username 'yy'
    v_single = data(call(c, 'create_vocab_quiz_session', {
        'title': '學弟水果單字聽力卷',
        'idempotency_key': 'admin-vocab-yy-1',
        'topic_group': '食物與飲食 01',
        'question_mode': 'listening',
        'count': 4,
        'scheduled_date': '2026-12-25',
        'target_user': 'yy',
    }, 'one'))
    assert v_single['created'] is True
    assert v_single['user_id'] == '2'
    assert v_single['url'].startswith('https://study.nex11.me/#vocab/session/')
    yy_vsid = v_single['session_id']

    # User '2' sees the assigned vocab quiz in list_custom_quizzes
    yy_quizzes = data(call(c, 'list_custom_quizzes', {}, 'two'))
    assert any(q['id'] == yy_vsid and q['quiz_type'] == 'vocab' for q in yy_quizzes['items'])

    # Admin can inspect user '2's vocab session report & progress
    rep = data(call(c, 'get_session_report', {'session_id': yy_vsid, 'target_user': '2'}, 'one'))
    assert rep['quiz_type'] == 'vocab'
    assert rep['user_id'] == '2'
    assert rep['summary']['total_questions'] == 4

    # Non-admin user '2' can read their own session report, but cannot pass target_user='1'
    own_rep = data(call(c, 'get_session_report', {'session_id': yy_vsid}, 'two'))
    assert own_rep['session_id'] == yy_vsid

    # 5. Admin dispatches a vocab quiz to ALL users
    v_all = data(call(c, 'create_vocab_quiz_session', {
        'title': '全員 1200 單字抽考',
        'idempotency_key': 'admin-vocab-all-1',
        'question_mode': 'en_to_zh',
        'count': 3,
        'target_user': 'all',
    }, 'one'))
    assert v_all['assigned_count'] >= 2
    assert {s['user_id'] for s in v_all['assigned_sessions']} >= {'1', '2'}

    # 6. Admin dispatches a question-bank quiz to ALL users
    q_all = data(call(c, 'create_quiz_session', {
        'title': '全員 APCS 練習',
        'question_ids': ['q1'],
        'idempotency_key': 'admin-q-all-1',
        'target_user': 'all',
    }, 'one'))
    assert q_all['assigned_count'] >= 2
    assert {s['user_id'] for s in q_all['assigned_sessions']} >= {'1', '2'}

    # Admin can read user '2's vocab_sessions via read_learning_records
    rec_u2 = data(call(c, 'read_learning_records', {'kind': 'vocab_sessions', 'target_user': '2'}, 'one'))
    assert rec_u2['target_user_id'] == '2'
    assert rec_u2['total'] >= 2


def test_apcs_coding_mcp_catalog_search_read_records_and_isolation(mcp_client, tmp_path, monkeypatch):
    import hashlib
    import time
    from apcs import init_schema as init_apcs_schema, digest as apcs_digest, encoded as apcs_encoded

    c = mcp_client
    private_dir = tmp_path / 'data/private'
    monkeypatch.setenv('STUDY_LIBRARY_DIR', str(private_dir))
    asset_dir = private_dir / 'apcs/assets'
    asset_dir.mkdir(parents=True, exist_ok=True)
    # Create a real tiny PNG asset using fitz
    img_pdf = fitz.open()
    pg = img_pdf.new_page(width=120, height=80)
    pg.insert_text((10, 40), 'Matrix Diagram')
    png_bytes = pg.get_pixmap().tobytes('png')
    img_pdf.close()
    asset_path = asset_dir / 'matrix.png'
    asset_path.write_bytes(png_bytes)
    asset_sha = hashlib.sha256(png_bytes).hexdigest()

    priv_coding = {
        'id': 'apcs201603p2',
        'kind': 'coding',
        'title': '矩陣轉換 (APCS 2016-03 中級)',
        'exam': '2016-03',
        'number': 2,
        'topic': '陣列與字串',
        'language': 'Python 3',
        'content_status': '公開題敘；非官方原卷版本',
        'visibility': 'private',
        'owner_user_id': '1',
        'body': '給定一個二維矩陣，請依操作序列逆推原始矩陣。',
        'samples': [{'input': '3 2 1\n1 1\n3 1\n1 2\n0\n', 'output': '2 3\n1 3 1\n1 1 2\n'}],
        'tests': [{'input': 'HIDDEN_IN_SECRET', 'output': 'HIDDEN_OUT_SECRET'}],
        'test_review': {'hidden': 1, 'sandbox': 'verified', 'test_sha256': 'SECRET_HASH'},
        'reference_code': 'def secret_ref(): pass',
        'comparator': 'tokens',
        'judge_ready': True,
        'judge_label': 'Study 自建評測',
        'limits': {'cpu_seconds': 2, 'memory_mib': 256, 'wall_seconds': 5},
        'solution': '### 解題核心思路\n倒序做逆操作。',
        'solution_url': 'https://example.test/editorial/p2',
        'sources': [{'label': 'AACPOJ', 'url': 'https://example.test/p2', 'sha256': 'a' * 64}],
        'assets': [{'name': '附圖 1', 'path': 'apcs/assets/matrix.png', 'sha256': asset_sha}],
    }
    pub_coding = {
        'id': 'apcs202406p1',
        'kind': 'coding',
        'title': '特技表演 (APCS 2024-06 初級)',
        'exam': '2024-06',
        'number': 1,
        'topic': '程式識讀與演算法',
        'language': 'Python 3',
        'content_status': '公開題敘；非官方原卷版本',
        'visibility': 'public',
        'owner_user_id': '1',
        'body': '計算最長嚴格遞減子陣列長度。',
        'samples': [{'input': '5\n5 4 3 6 2\n', 'output': '3\n'}],
        'tests': [],
        'comparator': 'tokens',
        'judge_ready': False,
        'judge_label': '僅範例試跑',
        'limits': {'cpu_seconds': 2, 'memory_mib': 256, 'wall_seconds': 5},
        'solution': '線性掃描計算遞減長度。',
        'solution_url': 'https://example.test/editorial/202406p1',
        'sources': [{'label': 'AACPOJ', 'url': 'https://example.test/202406p1', 'sha256': 'b' * 64}],
        'assets': [],
    }
    concept_prob = {
        'id': 'apcs201603c1',
        'kind': 'concept',
        'title': '觀念題 1',
        'exam': '2016-03',
        'number': 1,
        'topic': '程式識讀',
        'visibility': 'private',
        'owner_user_id': '1',
        'body': '此觀念題不應出現在 apcs_coding 中。',
        'options': ['A', 'B'],
        'correct': 'A',
        'sources': [{'label': 'APCS', 'url': 'https://example.test/c1', 'sha256': 'c' * 64}],
        'assets': [],
    }

    now = time.time()
    v_priv = apcs_digest(priv_coding)
    v_pub = apcs_digest(pub_coding)
    v_con = apcs_digest(concept_prob)

    with c.store() as db:
        init_apcs_schema(db)
        db.execute("INSERT OR REPLACE INTO study_roles(user_id, role, created) VALUES('1', 'admin', 1.0)")
        db.execute("INSERT OR REPLACE INTO study_users(user_id, username, display_name, role, last_seen) VALUES('1', 'yh', 'YH', 'admin', 100.0)")
        db.execute("INSERT OR REPLACE INTO study_users(user_id, username, display_name, role, last_seen) VALUES('2', 'yy', 'YY', 'student', 100.0)")
        for vid, p in ((v_priv, priv_coding), (v_pub, pub_coding), (v_con, concept_prob)):
            db.execute('INSERT INTO apcs_versions VALUES(?,?,?,1)', (vid, p['id'], apcs_encoded(p)))
        db.execute(
            'INSERT INTO apcs_drafts VALUES(?,?,?,?,?)',
            ('1', 'apcs201603p2', 'print("draft u1")\n', 2, now - 10),
        )
        db.execute(
            'INSERT INTO apcs_drafts VALUES(?,?,?,?,?)',
            ('2', 'apcs202406p1', 'print("draft u2")\n', 1, now - 5),
        )
        db.execute(
            'INSERT INTO apcs_submissions(id,user_id,request_id,version_id,mode,code,answer,state,result,created,started,finished,runtime) '
            'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            ('sub-u1-ac', '1', 'req-u1-0001', v_priv, 'judge', 'print("ok")\n', '', 'done',
             json.dumps({'verdict': 'AC', 'passed': 1, 'total': 1, 'scope': 'judge'}),
             now - 30, now - 29, now - 28, 'sha256:test'),
        )
        db.execute(
            'INSERT INTO apcs_submissions(id,user_id,request_id,version_id,mode,code,answer,state,result,created,started,finished,runtime) '
            'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            ('sub-u2-wa', '2', 'req-u2-0001', v_pub, 'sample', 'print(1)\n', '', 'done',
             json.dumps({'verdict': 'WA', 'passed': 0, 'total': 1, 'scope': 'sample'}),
             now - 20, now - 19, now - 18, 'sha256:test'),
        )
        db.execute(
            "INSERT OR REPLACE INTO apcs_meta VALUES('worker', ?)",
            (json.dumps({'time': now, 'runtime': 'sha256:test'}),),
        )

    # 1. Catalog reflects authorized APCS coding stats only (excludes concept)
    cat_u1 = data(call(c, 'list_catalog', token='one'))
    assert 'apcs_coding' in cat_u1['types']
    assert cat_u1['apcs_coding']['total'] == 2
    assert cat_u1['apcs_coding']['judge_ready'] == 1
    assert cat_u1['apcs_coding']['sample_only'] == 1
    assert cat_u1['apcs_coding']['levels'] == {'初級': 1, '中級': 1}
    assert set(cat_u1['apcs_coding']['topics']) == {'陣列與字串', '程式識讀與演算法'}

    # Non-owner user '2' only sees public APCS coding problem in catalog
    cat_u2 = data(call(c, 'list_catalog', token='two'))
    assert cat_u2['apcs_coding']['total'] == 1
    assert cat_u2['apcs_coding']['judge_ready'] == 0
    assert cat_u2['apcs_coding']['exams'] == ['2024-06']

    # 2. search(kind='all') and search(kind='apcs_coding') discovery & filters
    s_all_u1 = data(call(c, 'search', {'query': '矩陣轉換'}, 'one'))
    assert any(it['type'] == 'apcs_coding' and it['id'] == 'apcs201603p2' for it in s_all_u1['items'])
    assert not any(it['id'] == 'apcs201603c1' for it in s_all_u1['items'])

    # Non-owner cannot find private APCS problem via search
    assert data(call(c, 'search', {'query': '矩陣轉換'}, 'two'))['total'] == 0
    assert data(call(c, 'search', {'kind': 'apcs_coding'}, 'two'))['total'] == 1

    # Filter by level / judge_ready / year / subject exclusion
    assert data(call(c, 'search', {'kind': 'all', 'level': '中級', 'judge_ready': True}, 'one'))['total'] == 1
    assert data(call(c, 'search', {'kind': 'apcs_coding', 'year': 2024, 'compact': True}, 'one'))['items'][0]['id'] == 'apcs202406p1'
    assert data(call(c, 'search', {'kind': 'all', 'subject': '數學'}, 'one'))['total'] == 0
    # Never matches hidden test text
    assert data(call(c, 'search', {'query': 'HIDDEN_IN_SECRET'}, 'one'))['total'] == 0

    # 3. list_apcs_coding_problems with structured filters
    lst_u1 = data(call(c, 'list_apcs_coding_problems', {}, 'one'))
    assert lst_u1['summary']['total_authorized'] == 2
    assert lst_u1['summary']['solved'] == 1
    assert lst_u1['summary']['with_draft'] == 1
    assert data(call(c, 'list_apcs_coding_problems', {'progress_filter': 'solved'}, 'one'))['total'] == 1
    assert data(call(c, 'list_apcs_coding_problems', {'progress_filter': 'has_draft'}, 'one'))['items'][0]['id'] == 'apcs201603p2'
    assert data(call(c, 'list_apcs_coding_problems', {'exam': '2016'}, 'one'))['items'][0]['id'] == 'apcs201603p2'
    assert data(call(c, 'list_apcs_coding_problems', {'topic': '陣列與字串', 'level': '中級'}, 'one'))['total'] == 1

    # 4. read_content(kind='apcs_coding') & read_apcs_coding_problem & secret stripping
    rc = data(call(c, 'read_content', {'kind': 'apcs_coding', 'id': 'apcs201603p2'}, 'one'))
    assert rc['id'] == 'apcs201603p2'
    assert len(rc['samples']) == 1
    assert rc['test_summary']['hidden_test_count'] == 1
    assert rc['solution']['text'].startswith('### 解題核心思路')
    serialized_rc = json.dumps(rc, ensure_ascii=False)
    for forbidden in ('HIDDEN_IN_SECRET', 'HIDDEN_OUT_SECRET', 'SECRET_HASH', 'secret_ref', 'owner_user_id', 'test_review', 'apcs/assets/matrix.png', 'a' * 64):
        assert forbidden not in serialized_rc

    # read_apcs_coding_problem defaults to hiding solution unless requested
    rp_no_sol = data(call(c, 'read_apcs_coding_problem', {'problem_id': 'apcs201603p2'}, 'one'))
    assert 'solution' not in rp_no_sol
    assert rp_no_sol['draft']['code'] == 'print("draft u1")\n'
    assert len(rp_no_sol['submissions']) == 1 and rp_no_sol['submissions'][0]['verdict'] == 'AC'
    assert rp_no_sol['progress']['solved'] is True
    assert 'tests' not in rp_no_sol and 'reference_code' not in rp_no_sol and 'test_review' not in rp_no_sol

    rp_sol = data(call(c, 'read_apcs_coding_problem', {'problem_id': 'apcs201603p2', 'include_solution': True}, 'one'))
    assert '倒序做逆操作' in rp_sol['solution']

    # Concept problem is rejected by coding reader
    assert call(c, 'read_apcs_coding_problem', {'problem_id': 'apcs201603c1'}, 'one')['isError']
    assert call(c, 'read_content', {'kind': 'apcs_coding', 'id': 'apcs201603c1'}, 'one')['isError']

    # Non-owner blocked from reading private coding problem & its asset image
    assert call(c, 'read_content', {'kind': 'apcs_coding', 'id': 'apcs201603p2'}, 'two')['isError']
    assert call(c, 'read_apcs_coding_problem', {'problem_id': 'apcs201603p2'}, 'two')['isError']
    assert call(c, 'read_image', {'kind': 'apcs_asset', 'id': 'apcs201603p2', 'index': 0}, 'two')['isError']

    # Owner can read APCS asset image
    img = call(c, 'read_image', {'kind': 'apcs_asset', 'id': 'apcs201603p2', 'index': 0}, 'one')
    assert not img.get('isError') and img['content'][0]['type'] == 'image'

    # 5. Judging records & drafts via both read_learning_records and get_apcs_coding_records
    rec_subs = data(call(c, 'read_learning_records', {'kind': 'apcs_submissions'}, 'one'))
    assert rec_subs['total'] == 1 and rec_subs['items'][0]['id'] == 'sub-u1-ac'
    rec_drafts = data(call(c, 'read_learning_records', {'kind': 'apcs_drafts'}, 'one'))
    assert rec_drafts['total'] == 1 and rec_drafts['items'][0]['problem_id'] == 'apcs201603p2'

    apcs_rec_u1 = data(call(c, 'get_apcs_coding_records', {'submission_id': 'sub-u1-ac'}, 'one'))
    assert apcs_rec_u1['summary']['solved_problems'] == 1
    assert apcs_rec_u1['summary']['worker_status']['available'] is True
    assert apcs_rec_u1['submissions'][0]['code'] == 'print("ok")\n'

    # Non-owner cannot inspect user 1's submission_id
    assert call(c, 'get_apcs_coding_records', {'submission_id': 'sub-u1-ac'}, 'two')['isError']

    # 6. Cross-account admin / non-admin 403 isolation
    for tool_name, tool_args in (
        ('list_apcs_coding_problems', {'target_user': '1'}),
        ('read_apcs_coding_problem', {'problem_id': 'apcs202406p1', 'target_user': '1'}),
        ('get_apcs_coding_records', {'target_user': '1'}),
        ('read_learning_records', {'kind': 'apcs_submissions', 'target_user': '1'}),
        ('read_learning_records', {'kind': 'apcs_drafts', 'target_user': '1'}),
    ):
        res_denied = call(c, tool_name, tool_args, 'two')
        assert res_denied['isError'] and '403' in str(res_denied)

    # Admin ('1') can inspect user '2' ('yy') records & drafts
    admin_u2_list = data(call(c, 'list_apcs_coding_problems', {'target_user': 'yy'}, 'one'))
    assert admin_u2_list['target_user_id'] == '2'
    assert admin_u2_list['total'] == 1 and admin_u2_list['items'][0]['id'] == 'apcs202406p1'

    admin_u2_rec = data(call(c, 'get_apcs_coding_records', {'target_user': '2', 'mode': 'sample', 'verdict': 'WA', 'include_code': True}, 'one'))
    assert admin_u2_rec['target_user_id'] == '2'
    assert admin_u2_rec['total_submissions_filtered'] == 1
    assert admin_u2_rec['submissions'][0]['code'] == 'print(1)\n'
    assert len(admin_u2_rec['drafts']) == 1 and admin_u2_rec['drafts'][0]['problem_id'] == 'apcs202406p1'

    # 7. Pure reads did not mutate apcs_submissions or apcs_drafts
    with c.store() as db:
        assert db.execute('SELECT count(*) FROM apcs_submissions').fetchone()[0] == 2
        assert db.execute('SELECT count(*) FROM apcs_drafts').fetchone()[0] == 2
