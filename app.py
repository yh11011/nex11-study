"""Study: versioned questions, deterministic grading and private learning records."""
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager, asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Header, Response
from fastapi.responses import FileResponse
from jose import jwt, JWTError
from pydantic import BaseModel, Field
from scripts.audit_question_db import audit_question

ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get('STUDY_DB', ROOT / 'data/study.db'))
CATALOG_PATH = ROOT / 'data/catalog.json'
AUTH_URL = os.environ.get('AUTH_SERVICE_URL', 'http://127.0.0.1:615')
@asynccontextmanager
async def lifespan(app):
    async with study_mcp.session_manager.run():
        yield

app = FastAPI(lifespan=lifespan, title='Study', docs_url=None, redoc_url=None, openapi_url=None)


@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS question_versions (
          id TEXT PRIMARY KEY, source_id TEXT NOT NULL, version TEXT NOT NULL,
          status TEXT NOT NULL, content TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL, questions TEXT NOT NULL,
          created REAL NOT NULL, filters TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS session_positions (
          session_id TEXT PRIMARY KEY REFERENCES sessions(id), question_id TEXT NOT NULL REFERENCES question_versions(id));
        CREATE TABLE IF NOT EXISTS drafts (
          session_id TEXT NOT NULL REFERENCES sessions(id), question_id TEXT NOT NULL REFERENCES question_versions(id),
          content TEXT NOT NULL, revision INTEGER NOT NULL, updated REAL NOT NULL,
          PRIMARY KEY(session_id,question_id));
        CREATE TABLE IF NOT EXISTS attempts (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL, session_id TEXT NOT NULL REFERENCES sessions(id),
          question_id TEXT NOT NULL REFERENCES question_versions(id), submission_id TEXT NOT NULL,
          answer TEXT NOT NULL, note TEXT NOT NULL, confidence TEXT NOT NULL, elapsed INTEGER NOT NULL,
          method TEXT NOT NULL, result TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', created REAL NOT NULL,
          UNIQUE(user_id, submission_id), UNIQUE(session_id,question_id));
        CREATE INDEX IF NOT EXISTS attempts_user ON attempts(user_id,created);
        PRAGMA user_version=1;
        ''')


def import_catalog():
    if not CATALOG_PATH.exists():
        return
    catalog = json.loads(CATALOG_PATH.read_text())
    with db() as c:
        c.execute('UPDATE question_versions SET active=0')
        for original in catalog['questions']:
            q = dict(original)
            if q.get('status') == 'ready':
                problems = audit_question(q)
                if problems:
                    q['status'] = 'disputed'
                    prior = str(q.get('issue', '')).strip()
                    guard = '匯入檢查未通過：' + '；'.join(problems)
                    q['issue'] = (prior + '；' + guard).strip('；') if prior else guard
            payload = json.dumps(q, ensure_ascii=False, sort_keys=True)
            version = hashlib.sha256(payload.encode()).hexdigest()[:16]
            qid = q['source_id'] + '-' + version
            c.execute('INSERT INTO question_versions VALUES(?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET active=1',
                      (qid, q['source_id'], version, q['status'], payload))


def user(authorization: str = Header(default='')):
    try:
        secret = os.environ.get('JWT_SECRET_KEY', '')
        if not secret or not authorization.startswith('Bearer '):
            raise ValueError()
        claims = jwt.decode(authorization[7:], secret, algorithms=['HS256'], options={'require_exp': True, 'require_sub': True})
        if not str(claims['sub']).isdigit():
            raise ValueError()
        return str(claims['sub'])
    except (JWTError, ValueError, KeyError):
        raise HTTPException(401, '請重新登入，草稿仍會保留')


def unpack(row):
    q = json.loads(row['content'])
    q.update(id=row['id'], version=row['version'])
    q['exam'] = exam_number(q)
    return q


def exam_number(q):
    if q['subject'] == 'APCS':
        return 0
    match = re.search(r'(?<!\d)(?:11\d|12\d)([12])([123])(?=\D)', q.get('source', ''))
    return int(match.group(2)) if match else 0


def public(q):
    return {k: q[k] for k in ('id','source_id','version','subject','year','exam','number','kind','grading','concept','body','options','images','page','source','status')}


def question(c, qid):
    r = c.execute('SELECT * FROM question_versions WHERE id=?', (qid,)).fetchone()
    if not r:
        raise HTTPException(404, '找不到題目')
    return unpack(r)


def session(c, sid, uid):
    s = c.execute('SELECT * FROM sessions WHERE id=? AND user_id=?', (sid, uid)).fetchone()
    if not s:
        raise HTTPException(404, '找不到練習')
    return s


def belongs(c, sid, qid, uid):
    s = session(c, sid, uid)
    if qid not in json.loads(s['questions']):
        raise HTTPException(404, '題目不在這次練習內')
    return question(c, qid)


class Login(BaseModel):
    username_or_email: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


@app.post('/study/api/login')
def login(body: Login, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        r = httpx.post(AUTH_URL + '/login', json=body.model_dump(), timeout=15)
        if r.status_code != 200:
            raise HTTPException(401 if r.status_code in (400,401,403) else 503, '登入失敗，請確認帳號密碼或稍後再試')
        return r.json()
    except httpx.HTTPError:
        raise HTTPException(503, '登入服務暫時無法使用')


@app.middleware('http')
async def headers(request, call_next):
    if request.scope['path'] == '/study/mcp':
        request.scope['path'] = '/study/mcp/'
        request.scope['raw_path'] = b'/study/mcp/'
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'same-origin'
    if '/api/' in request.url.path or '/mcp' in request.url.path or '/.well-known/' in request.url.path:
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.get('/study/api/health')
def health():
    with db() as c:
        count = c.execute("SELECT count(*) FROM question_versions WHERE active=1 AND status='ready'").fetchone()[0]
    return {'status':'ok', 'ready_questions':count}


@app.get('/study/api/catalog')
def catalog(uid=Depends(user)):
    with db() as c:
        qs = [unpack(r) for r in c.execute('SELECT * FROM question_versions WHERE active=1')]
    subjects = []
    for name in ['國語文','英語文','數學 A','數學 B','物理','化學','地科','歷史','公民','APCS']:
        group = [q for q in qs if q['subject']==name]
        subjects.append({'name':name,'ready':sum(q['status']=='ready' for q in group),'pending':sum(q['status']!='ready' for q in group),
                         'concepts':sorted(set(q['concept'] for q in group if q['status']=='ready')),
                         'exams':sorted(set(q['exam'] for q in group if q['status']=='ready' and q['exam'])),
                         'years':sorted(set(q['year'] for q in group if q['status']=='ready' and q['year']))})
    return {'subjects':subjects,'years':[112,113,114]}


@app.get('/study/api/questions')
def questions(subject: str = '', concept: str = '', year: int = 0, exam: int = 0, uid=Depends(user)):
    with db() as c:
        qs = [unpack(r) for r in c.execute("SELECT * FROM question_versions WHERE active=1 AND status='ready'")]
    return [public(q) for q in qs if (not subject or q['subject']==subject) and (not concept or q['concept']==concept) and (not year or q['year']==year) and (not exam or q['exam']==exam)]


class NewSession(BaseModel):
    subject: Literal['國語文','英語文','數學 A','數學 B','物理','化學','地科','歷史','公民','APCS'] = '數學 A'
    concept: str = Field(default='', max_length=200)
    year: int = 0
    exam: Literal[0,1,2,3] = 0
    count: Literal[5,10,20] = 10
    mode: Literal['practice','review','recommended'] = 'practice'


def records(c, uid):
    return [dict(r) for r in c.execute('SELECT a.*,q.source_id,q.content FROM attempts a JOIN question_versions q ON q.id=a.question_id WHERE a.user_id=? ORDER BY a.created,a.rowid', (uid,))]


def metrics(rows):
    first, latest = {}, {}
    for r in rows:
        first.setdefault(r['source_id'],r)
        latest[r['source_id']]=r
    groups={}
    for r in first.values():
        q=json.loads(r['content']); key=(q['subject'],q['concept'])
        g=groups.setdefault(key,{'subject':key[0],'concept':key[1],'total':0,'correct':0,'self':{'correct':0,'partial':0,'wrong':0,'pending':0},'uncertain':0})
        if r['method']=='auto':
            g['total']+=1; g['correct']+=r['result']=='correct'
        else:
            g['self'][r['result']]+=1
        g['uncertain']+=r['confidence'] in ('unsure','guess')
    for g in groups.values():
        g['rate']=round(g['correct']/g['total']*100) if g['total'] else None
        g['state']='insufficient' if g['total']<5 else ('weak' if g['correct']/g['total']<.7 else 'steady')
    return first, latest, list(groups.values())


@app.post('/study/api/sessions')
def new_session(body: NewSession, uid=Depends(user)):
    with db() as c:
        first,latest,groups=metrics(records(c,uid))
        weak={(g['subject'],g['concept']) for g in groups if g['state']=='weak'}
        qs=[unpack(r) for r in c.execute("SELECT * FROM question_versions WHERE active=1 AND status='ready'")]
        qs=[q for q in qs if q['subject']==body.subject and (not body.concept or q['concept']==body.concept) and (not body.year or q['year']==body.year) and (not body.exam or q['exam']==body.exam)]
        def rank(q):
            r=latest.get(q['source_id'])
            if not r: return (0,0,q['source_id'])
            return (1 if r['result'] in ('wrong','partial') else 2 if r['confidence'] in ('guess','unsure') else 3,r['created'],q['source_id'])
        if body.mode=='review':
            qs=[q for q in qs if (r:=latest.get(q['source_id'])) and (r['result'] in ('wrong','partial') or r['confidence'] in ('guess','unsure'))]
        if body.mode=='recommended':
            qs=[q for q in qs if ((q['subject'],q['concept']) in weak and q['source_id'] not in latest) or ((r:=latest.get(q['source_id'])) and (r['result'] in ('wrong','partial') or r['confidence'] in ('guess','unsure')))]
        qs=sorted(qs,key=rank)[:body.count]
        if not qs: raise HTTPException(422,'目前沒有符合條件的可練習題目，請調整篩選或先開始一般練習')
        sid=str(uuid.uuid4())
        c.execute('INSERT INTO sessions VALUES(?,?,?,?,?)',(sid,uid,json.dumps([q['id'] for q in qs]),time.time(),body.model_dump_json()))
    return {'id':sid,'count':len(qs)}


@app.get('/study/api/sessions')
def sessions(uid=Depends(user)):
    with db() as c:
        result=[]
        for r in c.execute('SELECT * FROM sessions WHERE user_id=? ORDER BY created DESC LIMIT 30',(uid,)):
            s=dict(r); s['questions']=json.loads(s['questions']); s['filters']=json.loads(s['filters'])
            s['submitted']=c.execute('SELECT count(*) FROM attempts WHERE session_id=?',(s['id'],)).fetchone()[0]
            result.append(s)
    return result


def attempt_output(c,r):
    d=dict(r); d['answer']=json.loads(d['answer']); q=question(c,d['question_id'])
    d['question']=public(q); d['reference']=q['answer']; d['reference_images']=q.get('answer_images',[])
    return d


@app.get('/study/api/sessions/{sid}')
def get_session(sid:str, uid=Depends(user)):
    with db() as c:
        s=session(c,sid,uid)
        position=c.execute('SELECT question_id FROM session_positions WHERE session_id=?',(sid,)).fetchone()
        return {'id':sid,'cursor':position['question_id'] if position else None,'filters':json.loads(s['filters']), 'questions':[public(question(c,qid)) for qid in json.loads(s['questions'])],
                'drafts':{r['question_id']:{**json.loads(r['content']),'revision':r['revision']} for r in c.execute('SELECT * FROM drafts WHERE session_id=?',(sid,))},
                'attempts':[attempt_output(c,r) for r in c.execute('SELECT * FROM attempts WHERE session_id=? ORDER BY created',(sid,))]}


class Position(BaseModel):
    question_id: str = Field(max_length=200)


@app.put('/study/api/sessions/{sid}/position')
def position(sid:str,body:Position,uid=Depends(user)):
    with db() as c:
        belongs(c,sid,body.question_id,uid)
        c.execute('INSERT INTO session_positions VALUES(?,?) ON CONFLICT(session_id) DO UPDATE SET question_id=excluded.question_id',(sid,body.question_id))
    return {'ok':True}


class Work(BaseModel):
    answer: list[str] | str = ''
    note: str = Field(default='',max_length=5000)
    confidence: Literal['','sure','unsure','guess'] = ''
    elapsed: int = Field(default=0,ge=0,le=86400)


class Draft(Work):
    revision: int = Field(default=0,ge=0)


@app.put('/study/api/sessions/{sid}/drafts/{qid}')
def save_draft(sid:str,qid:str,body:Draft,uid=Depends(user)):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        belongs(c,sid,qid,uid)
        if c.execute('SELECT 1 FROM attempts WHERE session_id=? AND question_id=?',(sid,qid)).fetchone():
            raise HTTPException(409,'此題已提交')
        old=c.execute('SELECT revision FROM drafts WHERE session_id=? AND question_id=?',(sid,qid)).fetchone()
        rev=old['revision'] if old else 0
        if body.revision!=rev: raise HTTPException(409,'草稿已在另一個頁面更新，請重新載入')
        validate_work(body)
        c.execute('INSERT INTO drafts VALUES(?,?,?,?,?) ON CONFLICT(session_id,question_id) DO UPDATE SET content=excluded.content,revision=excluded.revision,updated=excluded.updated',
                  (sid,qid,body.model_dump_json(exclude={'revision'}),rev+1,time.time()))
    return {'revision':rev+1}


class Submission(Work):
    submission_id: str = Field(min_length=8,max_length=100)


def validate_work(body):
    if len(json.dumps(body.answer))>10000: raise HTTPException(422,'答案過長')


@app.post('/study/api/sessions/{sid}/attempts/{qid}')
def submit(sid:str,qid:str,body:Submission,uid=Depends(user)):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        q=belongs(c,sid,qid,uid)
        existing=c.execute('SELECT * FROM attempts WHERE user_id=? AND submission_id=?',(uid,body.submission_id)).fetchone()
        if existing:
            if existing['session_id']!=sid or existing['question_id']!=qid or json.loads(existing['answer'])!=body.answer:
                raise HTTPException(409,'提交識別已用於不同答案')
            return attempt_output(c,existing)
        if c.execute('SELECT 1 FROM attempts WHERE session_id=? AND question_id=?',(sid,qid)).fetchone():
            raise HTTPException(409,'此題已提交，請重新載入查看結果')
        validate_work(body)
        if q['kind'] in ('single','multiple'):
            if not isinstance(body.answer,list) or not body.answer or len(set(body.answer))!=len(body.answer) or not set(body.answer)<=set(q['options']):
                raise HTTPException(422,'請選擇有效選項')
            if q['kind']=='single' and len(body.answer)!=1: raise HTTPException(422,'單選題只能選一個答案')
            if q.get('grading') == 'record' or not q.get('correct'):
                result='pending'; method='self'
            else:
                result='correct' if set(body.answer)==set(q['correct']) else 'wrong'; method='auto'
        else:
            if not isinstance(body.answer,str) or not body.answer.strip(): raise HTTPException(422,'請先輸入答案')
            result='pending'; method='self'
        aid=str(uuid.uuid4())
        c.execute('INSERT INTO attempts(id,user_id,session_id,question_id,submission_id,answer,note,confidence,elapsed,method,result,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                  (aid,uid,sid,qid,body.submission_id,json.dumps(body.answer,ensure_ascii=False),body.note,body.confidence,body.elapsed,method,result,time.time()))
        c.execute('DELETE FROM drafts WHERE session_id=? AND question_id=?',(sid,qid))
        return attempt_output(c,c.execute('SELECT * FROM attempts WHERE id=?',(aid,)).fetchone())


class Assessment(BaseModel):
    result: Literal['correct','partial','wrong','pending'] | None = None
    reason: Literal['','concept','calculation','reading','start','other'] = ''


@app.patch('/study/api/attempts/{aid}')
def assess(aid:str,body:Assessment,uid=Depends(user)):
    with db() as c:
        r=c.execute('SELECT * FROM attempts WHERE id=? AND user_id=?',(aid,uid)).fetchone()
        if not r: raise HTTPException(404,'找不到作答')
        if body.result is not None and r['method']!='self': raise HTTPException(422,'自動判分結果不能修改')
        c.execute('UPDATE attempts SET result=?,reason=? WHERE id=?',(body.result or r['result'],body.reason,aid))
        return attempt_output(c,c.execute('SELECT * FROM attempts WHERE id=?',(aid,)).fetchone())


@app.get('/study/api/history')
def history(uid=Depends(user)):
    with db() as c:
        return [attempt_output(c,r) for r in c.execute('SELECT * FROM attempts WHERE user_id=? ORDER BY created DESC LIMIT 300',(uid,))]


@app.get('/study/api/analytics')
def analytics(uid=Depends(user)):
    with db() as c:
        rows=records(c,uid); first,latest,groups=metrics(rows)
    auto=[r for r in first.values() if r['method']=='auto']
    reasons={k:sum(r['reason']==k for r in rows) for k in ['concept','calculation','reading','start','other']}
    return {'unique':len(first),'attempts':len(rows),'correct':sum(r['result']=='correct' for r in auto),'auto_total':len(auto),
            'review':sum(r['result'] in ('wrong','partial') or r['confidence'] in ('unsure','guess') for r in latest.values()),
            'pending':sum(r['result']=='pending' for r in rows),'groups':groups,'reasons':reasons,
            'improved':sum(first[k]['result'] in ('wrong','partial') and r['result']=='correct' for k,r in latest.items())}


@app.get('/study/api/media/{qid}/{category}/{index}')
def media(qid:str,category:Literal['question','answer'],index:int,uid=Depends(user)):
    with db() as c:
        q=question(c,qid)
        access=c.execute('SELECT 1 FROM attempts WHERE question_id=? AND user_id=?',(qid,uid)).fetchone()
        if category=='answer' and not access: raise HTTPException(403,'提交後才能查看參考答案')
        if q['status']!='ready' and not access: raise HTTPException(404,'題目尚未開放')
        images=q['images'] if category=='question' else q.get('answer_images',[])
        if index<0 or index>=len(images): raise HTTPException(404,'找不到圖片')
        target=(ROOT/'data/rendered'/images[index]).resolve()
        if not target.is_relative_to((ROOT/'data/rendered').resolve()) or not target.is_file(): raise HTTPException(404,'找不到圖片')
        return FileResponse(target)


init_db()
from library import install as install_library
library_access = install_library(app, db, user, ROOT)
from notes import install as install_notes
notes_access = install_notes(app, user, ROOT)
from study_mcp import install as install_mcp
study_mcp = install_mcp(app, db, user, ROOT, unpack, question, library_access, notes_access, analytics)


@app.get('/study/{path:path}')
def frontend(path:str):
    dist=Path(os.environ.get('STUDY_DIST',ROOT/'dist')); target=(dist/path).resolve()
    if target.is_relative_to(dist.resolve()) and target.is_file():
        return FileResponse(target,headers={'Cache-Control':'public, max-age=31536000, immutable' if path.startswith('assets/') else 'no-cache'})
    if path.startswith(('api/','assets/')): raise HTTPException(404)
    if not (dist/'index.html').exists(): raise HTTPException(503,'前端尚未建置')
    return FileResponse(dist/'index.html',headers={'Cache-Control':'no-cache'})


init_db()
import_catalog()
