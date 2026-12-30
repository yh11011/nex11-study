"""Study: versioned questions, deterministic grading and private learning records."""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
import unicodedata
from contextlib import contextmanager, asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Header, Response, Query
from fastapi.responses import FileResponse
from jose import jwt, JWTError
from pydantic import BaseModel, Field
from scripts.audit_question_db import audit_question
from scripts.question_quality import quality_problem
from scripts.catalog_store import extract_difficulty_number, import_catalog_into
from curriculum_units import init_schema as init_unit_schema, unit_catalog, unit_sources
from question_bank import init_bank_schema, upsert_paper_package

ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get('STUDY_DB', ROOT / 'data/study.db'))
CATALOG_PATH = Path(os.environ.get('STUDY_CATALOG', str(ROOT / 'data/catalog.json')))
AUTH_URL = os.environ.get('AUTH_SERVICE_URL', 'http://127.0.0.1:615')
@asynccontextmanager
async def lifespan(app):
    async with study_mcp.session_manager.run():
        try:
            yield
        finally:
            library_access["learning"].runtime.close()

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
        CREATE TABLE IF NOT EXISTS questions (
          id TEXT PRIMARY KEY,
          source_id TEXT NOT NULL,
          question_type TEXT NOT NULL,
          stem TEXT NOT NULL,
          option_a TEXT,
          option_b TEXT,
          option_c TEXT,
          option_d TEXT,
          option_e TEXT,
          answer TEXT,
          explanation TEXT,
          difficulty TEXT,
          subject TEXT NOT NULL,
          year INTEGER,
          term TEXT,
          number TEXT,
          unit TEXT,
          concept TEXT,
          grading TEXT DEFAULT 'auto',
          status TEXT DEFAULT 'ready',
          images TEXT,
          source TEXT,
          version TEXT,
          active INTEGER NOT NULL DEFAULT 1,
          created_at REAL,
          updated_at REAL);
        CREATE INDEX IF NOT EXISTS idx_questions_source_id ON questions(source_id);
        CREATE INDEX IF NOT EXISTS idx_questions_subject ON questions(subject);
        CREATE INDEX IF NOT EXISTS idx_questions_year ON questions(year);
        CREATE INDEX IF NOT EXISTS idx_questions_type ON questions(question_type);
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL, questions TEXT NOT NULL,
          created REAL NOT NULL, filters TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS session_submissions (
          session_id TEXT PRIMARY KEY REFERENCES sessions(id),
          user_id TEXT NOT NULL, submission_id TEXT NOT NULL,
          payload TEXT NOT NULL, submitted_at REAL NOT NULL,
          UNIQUE(user_id, submission_id));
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
        CREATE TABLE IF NOT EXISTS question_feedbacks (
          id TEXT PRIMARY KEY,
          user_id TEXT NOT NULL,
          session_id TEXT,
          question_id TEXT NOT NULL REFERENCES question_versions(id),
          category TEXT NOT NULL,
          content TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'open',
          created REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_feedbacks_question ON question_feedbacks(question_id);
        CREATE INDEX IF NOT EXISTS idx_feedbacks_user ON question_feedbacks(user_id, created);
        PRAGMA user_version=1;
        ''')
        init_unit_schema(c)
        init_bank_schema(c)
        from vocab import ensure_vocab_schema
        ensure_vocab_schema(c)
        from study_mcp import ensure_quiz_schema
        ensure_quiz_schema(c)


def import_catalog():
    if not CATALOG_PATH.exists():
        return
    with db() as c:
        import_catalog_into(c, json.loads(CATALOG_PATH.read_text()))
        reg_path = CATALOG_PATH.parent / 'private' / 'published-papers.json'
        if reg_path.is_file():
            reg = json.loads(reg_path.read_text(encoding='utf-8'))
            for pkg in reg.get('papers', {}).values():
                upsert_paper_package(c, pkg, strict=False, skip_schema_init=True)


def get_jwt_secret() -> str:
    secret = os.environ.get('JWT_SECRET_KEY', '')
    if not secret:
        auth_env = ROOT.parent / 'auth/.env'
        if auth_env.exists():
            try:
                from dotenv import dotenv_values
                vals = dotenv_values(auth_env)
                secret = vals.get('JWT_SECRET_KEY', '') or ''
            except Exception:
                pass
    return secret


def user(authorization: str = Header(default='')):
    try:
        secret = get_jwt_secret()
        if not secret or not authorization.startswith('Bearer '):
            raise ValueError()
        claims = jwt.decode(authorization[7:], secret, algorithms=['HS256'], options={'require_exp': True, 'require_sub': True})
        sub = str(claims['sub'])
        if not (sub.isdigit() or sub.startswith('guest_')):
            raise ValueError()
        return sub
    except (JWTError, ValueError, KeyError):
        raise HTTPException(401, '請重新登入，草稿仍會保留')


def unpack(row):
    q = json.loads(row['content'])
    # Check stored content before legacy display fallbacks alter any fields.
    q['review_status'] = 'verified' if not quality_problem(q, True) else 'pending'
    q.update(id=row['id'], version=row['version'])
    q['exam'] = exam_number(q)
    q['semester'] = semester_number(q)
    # If content was not migrated into structured schema (legacy version),
    # provide non-breaking fallback so display works without changing historical version
    if not q.get('stem'):
        q['stem'] = q.get('body', '')
    if 'choices' not in q:
        raw_opts = [str(o) for o in (q.get('options') or []) if str(o).strip()]
        present_keys = [key for key in ('option_a', 'option_b', 'option_c', 'option_d', 'option_e') if q.get(key)]
        if q.get('option_a') and q.get('option_b'):
            if len(raw_opts) == len(present_keys) and len(set(raw_opts)) == len(raw_opts):
                labels = raw_opts
            else:
                corr = [str(x) for x in (q.get('correct') or []) if str(x).strip()]
                if corr and all(x.isdigit() for x in corr):
                    use_digits = True
                elif corr and all(x.isalpha() for x in corr):
                    use_digits = False
                else:
                    use_digits = bool(raw_opts) and all(o.isdigit() for o in raw_opts)
                labels = [str(idx + 1) if use_digits else chr(65 + idx) for idx in range(len(present_keys))]
            q['choices'] = [
                {'value': labels[idx], 'label': labels[idx], 'text': str(q[key])}
                for idx, key in enumerate(present_keys)
            ]
        else:
            q['choices'] = [{'value': str(o), 'label': str(o), 'text': str(o)} for o in raw_opts]
    if 'interaction_kind' not in q:
        q['interaction_kind'] = q.get('kind', 'written')
    if 'passage_id' not in q:
        q['passage_id'] = None
    if 'passage_text' not in q:
        q['passage_text'] = None
    if 'difficulty' in q:
        q['difficulty'] = extract_difficulty_number(str(q.get('difficulty') or ''))
    if not q.get('display_number'):
        raw_num = str(q.get('number') or '')
        q['display_number'] = re.sub(r'^0+(?=\d)', '', raw_num)
    return q


def exam_coordinates(q):
    if q['subject'] == 'APCS' or q.get('exam_track') in ('cap', 'gsat', 'apcs', 'motorcycle'):
        return (0, 0)
    src = q.get('source', '')
    if not isinstance(src, str):
        src = str(src.get('name', '')) if isinstance(src, dict) else ''
    match = re.search(r'(?<!\d)(?:11\d|12\d)([12])([123])(?=\D)', src)
    return (int(match.group(1)), int(match.group(2))) if match else (0, 0)


def exam_number(q):
    return exam_coordinates(q)[1]


def semester_number(q):
    return exam_coordinates(q)[0]


FIGURE_DEPENDENCY = re.compile(r'如圖|附圖|見圖|下圖|右圖|左圖|圖[一二三四五六七八九十\d]|圖\s*\(|坐標圖|曲線圖|示意圖')
ANSWER_SNIPPET = re.compile(r'^\s*\d{1,3}\s*[.．、]\s*(?:解析|答案|答)\s*[:：]|^\s*(?:解析|答案|答)\s*[:：]|^\s*\d{1,3}\s*[.．、]\s*答\s*[:：]?\s*[A-E1-5]')
ANSWER_MARKERS = ('參考答案', '試題答案', '試題詳解', '簡答對照表', '請依原題作答', '請依下方原卷作答', '來源逐題文字不完整')


def is_stable(q: dict) -> bool:
    stem = str(q.get('stem') or '').strip()
    if not stem:
        return False
    is_moto = q.get('subject') == '機車筆試'
    if is_moto:
        if len(stem) < 5:
            return False
    else:
        if len(stem) < 5:
            return False
        if len(stem) < 11 and not (stem.endswith(('？', '?', '：', ':')) or any(tag in stem for tag in ('如圖', '附圖'))):
            return False
    if ANSWER_SNIPPET.search(stem):
        return False
    if any(m in stem for m in ANSWER_MARKERS):
        return False
    if '聽力' in q.get('source_id', '') and not q.get('audio_materials'):
        return False
    is_ch = q.get('kind') in ('single', 'multiple') or q.get('question_type') in ('單選題', '多選題', '選擇題')
    if is_ch:
        choices = [ch for ch in q.get('choices', []) if str(ch.get('text', '')).strip()]
        if len(choices) < 2:
            return False
        if q.get('kind') in ('single', 'multiple') and (q.get('grading') == 'record' or not q.get('correct')):
            return False
    if FIGURE_DEPENDENCY.search(stem) and not q.get('images') and not q.get('inline_diagram'):
        return False
    return True


def public(q):
    fields = (
        'id', 'source_id', 'version', 'subject', 'sub_subject', 'year', 'semester', 'exam', 'number',
        'display_number', 'section_title', 'paper_id', 'paper_title', 'paper_order', 'exam_track', 'language',
        'kind', 'grading', 'concept', 'body', 'options', 'images', 'page',
        'source', 'status', 'stem', 'choices', 'interaction_kind',
        'passage_id', 'passage_text',
        'question_type', 'option_a', 'option_b', 'option_c', 'option_d', 'option_e',
        'difficulty', 'content_origin', 'source_summary', 'review_status'
    )
    result = {k: q.get(k) for k in fields if k in q}
    if q.get('content_origin') == 'adapted':
        # Editorial explanations may contain a corrected key or derivation.
        # Before submission, provenance uses metadata only; the explanation is
        # returned separately by attempt_output after an authorized submission.
        result['source_summary'] = f"{q.get('year', '')} 學年度 {q.get('subject', '')}，原題 {q.get('number', '')}；原版保留供來源與歷史查閱。"
    return result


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
        data = r.json()
        try:
            uinfo = data.get('user') or {}
            token = data.get('access_token') or ''
            claims = jwt.get_unverified_claims(token) if token else {}
            uid_val = str(uinfo.get('id') or claims.get('sub') or '')
            uname = str(uinfo.get('username') or claims.get('username') or body.username_or_email)
            dname = str(uinfo.get('display_name') or claims.get('display_name') or '')
            if uid_val and not uid_val.startswith('guest_'):
                from vocab import record_study_user
                with db() as c:
                    role_row = c.execute('SELECT role FROM study_roles WHERE user_id=?', (uid_val,)).fetchone()
                    record_study_user(c, uid_val, uname, dname, role_row['role'] if role_row else 'student')
        except Exception:
            pass
        return data
    except httpx.HTTPError:
        raise HTTPException(503, '登入服務暫時無法使用')


REGISTER_ERRORS = {
    400: '帳號需 2–30 字（或有效 Email），密碼至少 8 個字元',
    409: '此帳號或 Email 已被註冊',
    422: '帳號需 2–30 字（或有效 Email），密碼至少 8 個字元',
    429: '註冊太頻繁，請稍後再試',
}


@app.post('/study/api/register')
def register(body: Login, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        r = httpx.post(AUTH_URL + '/register', json=body.model_dump(), timeout=15)
    except httpx.HTTPError:
        raise HTTPException(503, '註冊服務暫時無法使用')
    if r.status_code == 200:
        data = r.json()
        try:
            uinfo = data.get('user') or {}
            token = data.get('access_token') or ''
            claims = jwt.get_unverified_claims(token) if token else {}
            uid_val = str(uinfo.get('id') or claims.get('sub') or '')
            uname = str(uinfo.get('username') or claims.get('username') or body.username_or_email)
            dname = str(uinfo.get('display_name') or claims.get('display_name') or '')
            if uid_val and not uid_val.startswith('guest_'):
                from vocab import record_study_user
                with db() as c:
                    record_study_user(c, uid_val, uname, dname, 'student')
        except Exception:
            pass
        return data
    if r.status_code in REGISTER_ERRORS:
        raise HTTPException(r.status_code, REGISTER_ERRORS[r.status_code])
    raise HTTPException(503, '註冊服務暫時無法使用')


@app.post('/study/api/login/guest')
@app.post('/study/api/guest-login')
def guest_login(response: Response):
    response.headers['Cache-Control'] = 'no-store'
    secret = get_jwt_secret()
    if not secret:
        raise HTTPException(503, '訪客登入服務暫時無法使用')
    now = int(time.time())
    guest_uid = f"guest_{now}_{secrets.token_hex(4)}"
    payload = {
        'sub': guest_uid,
        'username': '訪客',
        'display_name': '訪客',
        'role': 'guest',
        'iat': now,
        'exp': now + 86400 * 30,
    }
    token = jwt.encode(payload, secret, algorithm='HS256')
    return {
        'access_token': token,
        'token_type': 'bearer',
        'user': {
            'id': guest_uid,
            'username': '訪客',
            'role': 'guest',
        }
    }


@app.middleware('http')
async def headers(request, call_next):
    if request.scope['path'] == '/study/mcp':
        request.scope['path'] = '/study/mcp/'
        request.scope['raw_path'] = b'/study/mcp/'
    elif request.scope['path'] == '/mcp':
        request.scope['path'] = '/mcp/'
        request.scope['raw_path'] = b'/mcp/'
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


TERM_SUBJECTS = ['國語文','英語文','數學 A','數學 B','物理','化學','地科','歷史','地理','公民','APCS']
GSAT_SUBJECTS = ['國綜','國寫','英文','數學 A','數學 B','社會','自然']
CAP_SUBJECTS = ['國文','英語','數學','社會','自然']


def _visible_clause(alias: str, uid: str) -> tuple[str, list]:
    return f"({alias}.visibility='public' OR {alias}.owner_user_id=?)", [str(uid)]


def _query_catalog_rows(
    c,
    uid: str,
    *,
    track: str = 'term',
    subject: str = '',
    sub_subject: str = '',
    concept: str = '',
    unit_id: int = 0,
    tag_id: str = '',
    interaction_kind: str = '',
    difficulty: int = 0,
    year: int = 0,
    exam: int = 0,
    semester: int = 0,
    paper_id: str = '',
    q_text: str = '',
    only_ready: bool = True,
):
    selected_sources = selected_unit_sources(c, unit_id, subject) if unit_id else None
    clauses = ["qv.active=1"]
    params: list = []

    if only_ready:
        clauses.append("qc.quality_status='ready'")
        clauses.append("qv.status='ready'")
        clauses.append("NOT EXISTS (SELECT 1 FROM question_audits qa WHERE qa.question_id = qv.id AND qa.audit_status = 'flagged')")

    vis_sql, vis_params = _visible_clause('qc', uid)
    clauses.append(vis_sql)
    params.extend(vis_params)

    if paper_id:
        clauses.append("qc.paper_id=?")
        params.append(paper_id)
    elif track != 'all':
        clauses.append("qc.track=?")
        params.append(track)

    if subject:
        clauses.append("qc.subject=?")
        params.append(subject)
    if sub_subject:
        clauses.append("qc.sub_subject=?")
        params.append(sub_subject)
    if concept:
        clauses.append("qc.concept=?")
        params.append(concept)
    if interaction_kind:
        clauses.append("qc.interaction_kind=?")
        params.append(interaction_kind)
    if difficulty:
        clauses.append("qc.difficulty=?")
        params.append(difficulty)
    if year:
        clauses.append("qc.year=?")
        params.append(year)
    if exam:
        clauses.append("qc.exam_no=?")
        params.append(exam)
    if semester:
        clauses.append("qc.semester=?")
        params.append(semester)
    if tag_id:
        clauses.append("EXISTS (SELECT 1 FROM question_tag_links qtl WHERE qtl.source_id=qc.source_id AND qtl.tag_id=?)")
        params.append(tag_id)
    if q_text.strip():
        terms = [t.strip() for t in q_text.strip().split() if t.strip()]
        for term in terms[:8]:
            like_pat = f'%{term}%'
            clauses.append(
                "EXISTS (SELECT 1 FROM question_fts fts WHERE fts.source_id=qc.source_id "
                "AND (fts.stem LIKE ? OR fts.choices_text LIKE ? OR fts.passage_text LIKE ? OR fts.concept LIKE ?))"
            )
            params.extend([like_pat, like_pat, like_pat, like_pat])

    order_by = "qc.paper_order ASC, qc.catalog_seq ASC" if paper_id else "qc.catalog_seq ASC"
    sql = f"""
        SELECT qv.*, qc.paper_id AS _paper_id, qc.paper_order AS _paper_order,
               qc.section_title AS _section_title, qc.display_number AS _display_number,
               qc.sub_subject AS _sub_subject, qc.track AS _track
        FROM question_catalog qc
        JOIN question_versions qv ON qv.id = qc.version_id
        WHERE {' AND '.join(clauses)}
        ORDER BY {order_by}
    """
    rows = c.execute(sql, params).fetchall()
    out = []
    for r in rows:
        q = unpack(r)
        if selected_sources is not None and q['source_id'] not in selected_sources:
            continue
        if only_ready and not is_stable(q):
            continue
        if not q.get('paper_id') and r['_paper_id']:
            q['paper_id'] = r['_paper_id']
        if not q.get('paper_order') and r['_paper_order']:
            q['paper_order'] = r['_paper_order']
        if not q.get('section_title') and r['_section_title']:
            q['section_title'] = r['_section_title']
        if not q.get('display_number') and r['_display_number']:
            q['display_number'] = r['_display_number']
        if not q.get('sub_subject') and r['_sub_subject']:
            q['sub_subject'] = r['_sub_subject']
        if not q.get('exam_track') and r['_track']:
            q['exam_track'] = r['_track']
        out.append(q)
    return out


@app.get('/study/api/papers')
def list_papers(
    track: Literal['term', 'gsat', 'apcs', 'cap'] = 'term',
    subject: str = '',
    year: int = 0,
    semester: int = Query(default=0, ge=0, le=2),
    exam: int = Query(default=0, ge=0, le=3),
    uid=Depends(user),
):
    with db() as c:
        vis_sql, vis_params = _visible_clause('ep', uid)
        clauses = ["ep.track=?", "ep.ready_count > 0", vis_sql]
        params: list = [track, *vis_params]
        if track == 'term':
            clauses.append("ep.id != 'term-apcs-authored'")
        if subject:
            clauses.append("ep.subject=?")
            params.append(subject)
        if year:
            clauses.append("ep.year=?")
            params.append(year)
        if semester:
            clauses.append("ep.semester=?")
            params.append(semester)
        if exam:
            clauses.append("ep.exam_no=?")
            params.append(exam)
        rows = c.execute(
            f"""SELECT ep.* FROM exam_papers ep
                WHERE {' AND '.join(clauses)}
                ORDER BY ep.year DESC, ep.semester ASC, ep.exam_no ASC, ep.subject ASC, ep.title ASC""",
            params,
        ).fetchall()
        if not rows:
            return {'papers': [], 'subjects': [], 'years': []}

        pids = [r['id'] for r in rows]
        ph = ','.join('?' for _ in pids)
        rdy_rows = c.execute(
            f"""SELECT qv.*, qc.paper_id AS _paper_id, qc.interaction_kind AS _interaction_kind,
                       qc.sub_subject AS _sub_subject
                FROM question_catalog qc
                JOIN question_versions qv ON qv.id = qc.version_id
                WHERE qc.paper_id IN ({ph}) AND qc.quality_status='ready' AND qv.status='ready' AND qv.active=1
                  AND NOT EXISTS (SELECT 1 FROM question_audits qa WHERE qa.question_id = qv.id AND qa.audit_status = 'flagged')""",
            pids,
        ).fetchall()
        ready_counts_by_paper: dict[str, int] = {}
        kinds_by_paper: dict[str, dict[str, int]] = {}
        subs_by_paper: dict[str, set[str]] = {}
        for rr in rdy_rows:
            q_obj = unpack(rr)
            if not is_stable(q_obj):
                continue
            pid_val = rr['_paper_id']
            ready_counts_by_paper[pid_val] = ready_counts_by_paper.get(pid_val, 0) + 1
            ik = rr['_interaction_kind'] or q_obj.get('interaction_kind', q_obj.get('kind', 'written'))
            kinds_by_paper.setdefault(pid_val, {})[ik] = kinds_by_paper.setdefault(pid_val, {}).get(ik, 0) + 1
            if rr['_sub_subject']:
                subs_by_paper.setdefault(pid_val, set()).add(rr['_sub_subject'])

        papers = []
        for r in rows:
            rc = ready_counts_by_paper.get(r['id'], 0)
            if rc <= 0:
                continue
            d = dict(r)
            d['ready_count'] = rc
            d['kind_counts'] = kinds_by_paper.get(r['id'], {})
            d['sub_subjects'] = sorted(subs_by_paper.get(r['id'], set()))
            papers.append(d)

        ordered_subjects = (
            [s for s in GSAT_SUBJECTS if any(p['subject'] == s for p in papers)]
            if track == 'gsat'
            else [s for s in CAP_SUBJECTS if any(p['subject'] == s for p in papers)]
            if track == 'cap'
            else [s for s in TERM_SUBJECTS if any(p['subject'] == s for p in papers)]
            if track == 'term'
            else sorted({p['subject'] for p in papers})
        )
        years = sorted({p['year'] for p in papers if p['year']}, reverse=True)
        return {'papers': papers, 'subjects': ordered_subjects, 'years': years}


@app.get('/study/api/catalog')
def catalog(track: Literal['term', 'gsat', 'apcs', 'cap'] = 'term', uid=Depends(user)):
    with db() as c:
        vis_sql, vis_params = _visible_clause('qc', uid)
        if track == 'term':
            raw_rows = c.execute(
                f"""SELECT qv.*, qc.quality_status AS _quality_status,
                           COALESCE(qa.audit_status, '') AS _audit_status,
                           qc.paper_id AS _paper_id
                    FROM question_catalog qc
                    JOIN question_versions qv ON qv.id = qc.version_id
                    LEFT JOIN question_audits qa ON qa.question_id = qv.id
                    WHERE qv.active=1 AND qc.track='term' AND {vis_sql}
                    ORDER BY qc.catalog_seq ASC""",
                vis_params,
            ).fetchall()
            qs = []
            paper_ready_sets: dict[str, set[str]] = {}
            for r in raw_rows:
                item = unpack(r)
                item['_quality_status'] = r['_quality_status']
                item['_audit_status'] = r['_audit_status']
                item['_is_ready'] = (
                    item['status'] == 'ready'
                    and r['_quality_status'] == 'ready'
                    and r['_audit_status'] != 'flagged'
                    and is_stable(item)
                )
                if item['_is_ready'] and r['_paper_id'] and r['_paper_id'] != 'term-apcs-authored':
                    paper_ready_sets.setdefault(item['subject'], set()).add(r['_paper_id'])
                qs.append(item)
            units, classified = unit_catalog(
                c, [q for q in qs if q['_is_ready']]
            )
            subjects = []
            for name in TERM_SUBJECTS:
                group = [q for q in qs if q['subject'] == name]
                ready_qs = [q for q in group if q['_is_ready']]
                subjects.append({
                    'name': name,
                    'ready': len(ready_qs),
                    'pending': len(group) - len(ready_qs),
                    'paper_count': len(paper_ready_sets.get(name, set())),
                    'concepts': sorted(set(q['concept'] for q in ready_qs)),
                    'units': [u for u in units if u['subject'] == name],
                    'unclassified': sum(q['source_id'] not in classified for q in ready_qs),
                    'semesters': sorted(set(q['semester'] for q in ready_qs if q['semester'])),
                    'exams': sorted(set(q['exam'] for q in ready_qs if q['exam'])),
                    'years': sorted(set(q['year'] for q in ready_qs if q['year'])),
                    'interaction_kinds': sorted(set(q.get('interaction_kind', q.get('kind', 'written')) for q in ready_qs)),
                })
            return {'track': 'term', 'subjects': subjects, 'years': [112, 113, 114]}

        # GSAT, CAP or APCS catalog via indexed question_catalog + taxonomy_tags
        cat_rows = c.execute(
            f"""SELECT qc.subject, qc.sub_subject, qc.year, qc.concept, qc.interaction_kind,
                       qc.quality_status, qc.source_id, qc.paper_id,
                       COALESCE(qa.audit_status, '') AS audit_status,
                       qv.status AS version_status
                FROM question_catalog qc
                JOIN question_versions qv ON qv.id = qc.version_id
                LEFT JOIN question_audits qa ON qa.question_id = qc.version_id
                WHERE qc.track=? AND qv.active=1 AND {vis_sql}""",
            [track, *vis_params],
        ).fetchall()
        tag_rows = c.execute(
            f"""SELECT tt.id, tt.category, tt.subject, tt.name, count(DISTINCT qtl.source_id) AS ready
                FROM taxonomy_tags tt
                JOIN question_tag_links qtl ON qtl.tag_id = tt.id
                JOIN question_catalog qc ON qc.source_id = qtl.source_id
                JOIN question_versions qv ON qv.id = qc.version_id
                LEFT JOIN question_audits qa ON qa.question_id = qc.version_id
                WHERE qc.track=? AND qc.quality_status='ready' AND qv.status='ready' AND qv.active=1
                  AND COALESCE(qa.audit_status, '') != 'flagged' AND {vis_sql}
                GROUP BY tt.id
                ORDER BY ready DESC, tt.name ASC""",
            [track, *vis_params],
        ).fetchall()
        paper_ready_by_subj: dict[str, set[str]] = {}
        for r in cat_rows:
            if r['quality_status'] == 'ready' and r['version_status'] == 'ready' and r['audit_status'] != 'flagged' and r['paper_id']:
                paper_ready_by_subj.setdefault(r['subject'], set()).add(r['paper_id'])
        subj_order = (
            GSAT_SUBJECTS if track == 'gsat'
            else CAP_SUBJECTS if track == 'cap'
            else sorted({r['subject'] for r in cat_rows})
        )
        subjects = []
        for name in subj_order:
            grp = [r for r in cat_rows if r['subject'] == name]
            rdy = [r for r in grp if r['quality_status'] == 'ready' and r['version_status'] == 'ready' and r['audit_status'] != 'flagged']
            subjects.append({
                'name': name,
                'ready': len(rdy),
                'pending': len(grp) - len(rdy),
                'paper_count': len(paper_ready_by_subj.get(name, set())),
                'concepts': sorted(set(r['concept'] for r in rdy if r['concept'])),
                'sub_subjects': sorted(set(r['sub_subject'] for r in rdy if r['sub_subject'])),
                'tags': [
                    {'id': tr['id'], 'category': tr['category'], 'name': tr['name'], 'ready': tr['ready']}
                    for tr in tag_rows if tr['subject'] == name
                ],
                'units': [],
                'unclassified': 0,
                'semesters': [],
                'exams': [],
                'years': sorted(set(r['year'] for r in rdy if r['year'])),
                'interaction_kinds': sorted(set(r['interaction_kind'] for r in rdy if r['interaction_kind'])),
            })
        all_years = sorted({r['year'] for r in cat_rows if r['quality_status'] == 'ready' and r['version_status'] == 'ready' and r['audit_status'] != 'flagged' and r['year']})
        return {'track': track, 'subjects': subjects, 'years': all_years}


@app.get('/study/api/questions')
def questions(
    response: Response,
    track: Literal['term', 'gsat', 'apcs', 'cap', 'all'] = 'term',
    paper_id: str = '',
    subject: str = '',
    sub_subject: str = '',
    concept: str = '',
    unit_id: int = Query(default=0, ge=0),
    tag_id: str = '',
    interaction_kind: str = '',
    difficulty: int = Query(default=0, ge=0, le=6),
    year: int = 0,
    exam: int = 0,
    semester: int = Query(default=0, ge=0, le=2),
    q: str = Query(default='', max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    uid=Depends(user),
):
    with db() as c:
        filtered = _query_catalog_rows(
            c, uid,
            track=track, paper_id=paper_id, subject=subject, sub_subject=sub_subject,
            concept=concept, unit_id=unit_id, tag_id=tag_id, interaction_kind=interaction_kind,
            difficulty=difficulty, year=year, exam=exam, semester=semester, q_text=q,
        )
    response.headers['X-Total-Count'] = str(len(filtered))
    response.headers['X-Next-Offset'] = str(offset + limit) if offset + limit < len(filtered) else ''
    return [public(item) for item in filtered[offset:offset + limit]]


def selected_unit_sources(c, unit_id, subject):
    try:
        return unit_sources(c, unit_id, subject)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class NewSession(BaseModel):
    track: Literal['term', 'gsat', 'apcs', 'cap'] = 'term'
    subject: str = Field(default='數學 A', max_length=50)
    sub_subject: str = Field(default='', max_length=50)
    concept: str = Field(default='', max_length=200)
    unit_id: int = Field(default=0, ge=0)
    tag_id: str = Field(default='', max_length=120)
    interaction_kind: Literal['', 'single', 'multiple', 'fill', 'essay'] = ''
    difficulty: int = Field(default=0, ge=0, le=6)
    year: int = 0
    exam: Literal[0, 1, 2, 3] = 0
    semester: Literal[0, 1, 2] = 0
    paper_id: str = Field(default='', max_length=200)
    count: Literal[5, 10, 20, 30] = 10
    mode: Literal['practice', 'review', 'recommended', 'paper'] = 'practice'


def records(c, uid):
    return [dict(r) for r in c.execute('SELECT a.*,q.source_id,q.content FROM attempts a JOIN question_versions q ON q.id=a.question_id WHERE a.user_id=? ORDER BY a.created,a.rowid', (uid,))]


def metrics(rows):
    active_rows = [r for r in rows if not r.get('skipped_broken')]
    first, latest = {}, {}
    for r in active_rows:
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
        g['uncertain']+=bool(r.get('uncertain')) or r['confidence'] in ('unsure','guess')
    for g in groups.values():
        g['rate']=round(g['correct']/g['total']*100) if g['total'] else None
        g['state']='insufficient' if g['total']<5 else ('weak' if g['correct']/g['total']<.7 else 'steady')
    return first, latest, list(groups.values())


@app.post('/study/api/sessions')
def new_session(body: NewSession, uid=Depends(user)):
    with db() as c:
        filters_data = body.model_dump()
        if body.mode == 'paper' or body.paper_id:
            if not body.paper_id:
                raise HTTPException(422, '整份考卷模式請先選定一份考卷')
            vis_sql, vis_params = _visible_clause('ep', uid)
            paper_row = c.execute(
                f"SELECT * FROM exam_papers ep WHERE ep.id=? AND {vis_sql}",
                [body.paper_id, *vis_params],
            ).fetchone()
            if not paper_row:
                raise HTTPException(404, '找不到指定的考卷或無存取權限')
            qs = _query_catalog_rows(c, uid, track=paper_row['track'], paper_id=body.paper_id)
            if not qs:
                raise HTTPException(422, '此考卷目前沒有可練習的已就緒題目')
            filters_data.update(
                track=paper_row['track'],
                subject=paper_row['subject'],
                year=paper_row['year'],
                semester=paper_row['semester'],
                exam=paper_row['exam_no'],
                paper_id=paper_row['id'],
                paper_title=paper_row['title'],
                mode='paper',
            )
            sid = str(uuid.uuid4())
            c.execute(
                'INSERT INTO sessions(id,user_id,questions,created,filters) VALUES(?,?,?,?,?)',
                (sid, uid, json.dumps([q['id'] for q in qs]), time.time(), json.dumps(filters_data, ensure_ascii=False)),
            )
            return {'id': sid, 'count': len(qs), 'paper_title': paper_row['title']}

        valid_subjects = (
            set(TERM_SUBJECTS) if body.track == 'term'
            else set(GSAT_SUBJECTS) if body.track == 'gsat'
            else set(CAP_SUBJECTS) if body.track == 'cap'
            else {'APCS'}
        )
        if body.subject not in valid_subjects:
            raise HTTPException(422, f'不支援的科目：{body.subject}')

        first, latest, groups = metrics(records(c, uid))
        weak = {(g['subject'], g['concept']) for g in groups if g['state'] == 'weak'}
        flagged_ids = {r[0] for r in c.execute("SELECT question_id FROM question_audits WHERE audit_status='flagged'").fetchall()}
        qs = [q for q in _query_catalog_rows(
            c, uid,
            track=body.track, subject=body.subject, sub_subject=body.sub_subject,
            concept=body.concept, unit_id=body.unit_id, tag_id=body.tag_id,
            interaction_kind=body.interaction_kind, difficulty=body.difficulty,
            year=body.year, exam=body.exam, semester=body.semester,
        ) if q['id'] not in flagged_ids]
        def rank(q):
            r = latest.get(q['source_id'])
            if not r:
                return (0, 0, q['source_id'])
            return (1 if r['result'] in ('wrong', 'partial') else 2 if (r.get('uncertain') or r['confidence'] in ('guess', 'unsure')) else 3, r['created'], q['source_id'])
        if body.mode == 'review':
            qs = [q for q in qs if (r := latest.get(q['source_id'])) and (r['result'] in ('wrong', 'partial') or r.get('uncertain') or r['confidence'] in ('guess', 'unsure'))]
        if body.mode == 'recommended':
            qs = [q for q in qs if ((q['subject'], q['concept']) in weak and q['source_id'] not in latest) or ((r := latest.get(q['source_id'])) and (r['result'] in ('wrong', 'partial') or r.get('uncertain') or r['confidence'] in ('guess', 'unsure')))]
        qs = sorted(qs, key=rank)[:body.count]
        if not qs:
            raise HTTPException(422, '目前沒有符合條件的可練習題目，請調整篩選或先開始一般練習')
        sid = str(uuid.uuid4())
        c.execute(
            'INSERT INTO sessions(id,user_id,questions,created,filters) VALUES(?,?,?,?,?)',
            (sid, uid, json.dumps([q['id'] for q in qs]), time.time(), json.dumps(filters_data, ensure_ascii=False)),
        )
    return {'id': sid, 'count': len(qs)}


@app.get('/study/api/sessions')
def sessions(uid=Depends(user)):
    with db() as c:
        result=[]
        for r in c.execute('SELECT * FROM sessions WHERE user_id=? ORDER BY created DESC LIMIT 30',(uid,)):
            s=dict(r); s['questions']=json.loads(s['questions']); s['filters']=json.loads(s['filters'])
            s['completed']=bool(c.execute('SELECT 1 FROM session_submissions WHERE session_id=?',(s['id'],)).fetchone())
            s['submitted']=c.execute('SELECT count(*) FROM attempts WHERE session_id=?',(s['id'],)).fetchone()[0]
            result.append(s)
    return result


@app.get('/study/api/ai-quizzes')
def ai_quizzes(uid=Depends(user)):
    with db() as c:
        rows = c.execute(
            "SELECT * FROM sessions WHERE user_id=? AND source='ai' ORDER BY scheduled_date DESC, created DESC",
            (uid,),
        ).fetchall()
        out = []
        for r in rows:
            qids = json.loads(r['questions'] or '[]')
            filt = json.loads(r['filters'] or '{}')
            completed = bool(c.execute('SELECT 1 FROM session_submissions WHERE session_id=?', (r['id'],)).fetchone())
            atts = c.execute('SELECT result, confidence, skipped_broken, uncertain FROM attempts WHERE session_id=?', (r['id'],)).fetchall()
            answered = len(atts)
            skipped_broken = sum(1 for a in atts if a['skipped_broken'])
            correct = sum(1 for a in atts if not a['skipped_broken'] and a['result'] == 'correct')
            uncertain = sum(1 for a in atts if not a['skipped_broken'] and (a['uncertain'] or a['confidence'] in ('unsure', 'guess')))
            if qids and answered >= len(qids):
                completed = True
            out.append({
                'id': r['id'],
                'quiz_type': 'question',
                'title': r['title'],
                'note': r['note'],
                'scheduled_date': r['scheduled_date'],
                'slot': r['slot'],
                'time_limit_sec': r['time_limit_sec'],
                'mode': filt.get('mode', 'practice'),
                'total_questions': len(qids),
                'answered_count': answered,
                'skipped_broken_count': skipped_broken,
                'correct_count': correct,
                'uncertain_count': uncertain,
                'completed': completed,
                'reviewed': bool(r['reviewed']),
                'review_note': r['review_note'],
                'created': r['created'],
            })
        vrows = c.execute(
            "SELECT * FROM vocab_sessions WHERE user_id=? AND source IN ('ai','admin') ORDER BY scheduled_date DESC, created_at DESC",
            (uid,),
        ).fetchall()
        for r in vrows:
            out.append({
                'id': r['id'],
                'quiz_type': 'vocab',
                'title': r['title'],
                'note': r['note'],
                'scheduled_date': r['scheduled_date'],
                'slot': 'extra',
                'time_limit_sec': 0,
                'mode': r['question_mode'],
                'total_questions': int(r['total_questions'] or 0),
                'answered_count': int(r['answered_count'] or 0),
                'skipped_broken_count': 0,
                'correct_count': int(r['correct_count'] or 0),
                'uncertain_count': 0,
                'completed': bool(r['completed']),
                'reviewed': bool(r['reviewed']),
                'review_note': r['review_note'],
                'created': r['created_at'],
            })
        out.sort(key=lambda x: (x['scheduled_date'] or '', x['created'] or 0), reverse=True)
        return out


def attempt_output(c,r):
    d=dict(r); d['answer']=json.loads(d['answer']); q=question(c,d['question_id'])
    d['skipped_broken']=bool(d.get('skipped_broken'))
    d['uncertain']=bool(d.get('uncertain'))
    d['question']=public(q); d['reference']=q['answer']; d['reference_images']=q.get('answer_images',[])
    d['explanation']=q.get('explanation', '')
    d['difficulty']=q.get('difficulty', '')
    d['source_reference']=library_access['source_reference'](q.get('source_sha256'),d['user_id'])
    return d


@app.get('/study/api/sessions/{sid}')
def get_session(sid:str, uid=Depends(user)):
    with db() as c:
        s=session(c,sid,uid)
        position=c.execute('SELECT question_id FROM session_positions WHERE session_id=?',(sid,)).fetchone()
        return {'id':sid,'completed':bool(c.execute('SELECT 1 FROM session_submissions WHERE session_id=?',(sid,)).fetchone()),'cursor':position['question_id'] if position else None,
                'source':s['source'] if 'source' in s.keys() else 'user',
                'title':s['title'] if 'title' in s.keys() else '',
                'note':s['note'] if 'note' in s.keys() else '',
                'scheduled_date':s['scheduled_date'] if 'scheduled_date' in s.keys() else '',
                'slot':s['slot'] if 'slot' in s.keys() else '',
                'time_limit_sec':s['time_limit_sec'] if 'time_limit_sec' in s.keys() else 0,
                'reviewed':bool(s['reviewed']) if 'reviewed' in s.keys() else False,
                'review_note':s['review_note'] if 'review_note' in s.keys() else '',
                'filters':json.loads(s['filters']), 'questions':[public(question(c,qid)) for qid in json.loads(s['questions'])],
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
    uncertain: bool = False
    skipped_broken: bool = False
    broken_reason: str = Field(default='',max_length=300)


class Draft(Work):
    revision: int = Field(default=0,ge=0)


@app.put('/study/api/sessions/{sid}/drafts/{qid}')
def save_draft(sid:str,qid:str,body:Draft,uid=Depends(user)):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        belongs(c,sid,qid,uid)
        ensure_session_open(c,sid)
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


def ensure_session_open(c,sid):
    if c.execute('SELECT 1 FROM session_submissions WHERE session_id=?',(sid,)).fetchone():
        raise HTTPException(409,'這組練習已交卷，請重新載入查看結果')


def _normalize_fill_answer(val: str) -> str:
    s = unicodedata.normalize('NFKC', str(val or '')).strip()
    s = s.replace('−', '-').replace('－', '-').replace('—', '-')
    s = re.sub(r'\s+', '', s)
    return s.upper()


def grade_work(q,body):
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
        if q.get('interaction_kind') == 'fill' and q.get('grading') == 'auto' and q.get('correct'):
            user_norm = _normalize_fill_answer(body.answer)
            expected_set = {_normalize_fill_answer(x) for x in q['correct'] if str(x).strip()}
            if expected_set:
                return 'auto', ('correct' if user_norm in expected_set else 'wrong')
        result='pending'; method='self'
    return method,result


class BatchSubmission(BaseModel):
    submission_id: str = Field(min_length=8,max_length=100)
    answers: dict[str, Work] = Field(max_length=200)


@app.post('/study/api/sessions/{sid}/submit')
def submit_session(sid:str,body:BatchSubmission,uid=Depends(user)):
    canonical=json.dumps(body.model_dump(exclude={'submission_id'}),sort_keys=True,ensure_ascii=False)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        s=session(c,sid,uid)
        previous=c.execute('SELECT * FROM session_submissions WHERE user_id=? AND submission_id=?',(uid,body.submission_id)).fetchone()
        if previous:
            if previous['session_id']!=sid or previous['payload']!=canonical:
                raise HTTPException(409,'交卷識別已用於不同答案')
        else:
            ensure_session_open(c,sid)
            question_ids=json.loads(s['questions'])
            if not set(body.answers)<=set(question_ids):
                raise HTTPException(422,'包含不屬於這組練習的題目')
            existing={r['question_id'] for r in c.execute('SELECT question_id FROM attempts WHERE session_id=?',(sid,))}
            if set(body.answers)&existing:
                raise HTTPException(409,'包含已提交題目，請重新載入')
            if not body.answers and not existing:
                raise HTTPException(422,'請至少完成一題再交卷')
            for qid,work in body.answers.items():
                q=belongs(c,sid,qid,uid)
                now = time.time()
                if work.skipped_broken:
                    validate_work(work)
                    method, result, reason, skip_flag = 'self', 'pending', 'other', 1
                    c.execute(
                        'INSERT INTO question_audits(question_id, audit_status, reason, updated_at) VALUES(?,?,?,?) '
                        'ON CONFLICT(question_id) DO UPDATE SET audit_status=excluded.audit_status, reason=excluded.reason, updated_at=excluded.updated_at',
                        (qid, 'flagged', (work.broken_reason or '學生作答回報題目有誤・略過').strip()[:300], now),
                    )
                else:
                    method,result=grade_work(q,work)
                    reason, skip_flag = '', 0
                aid=str(uuid.uuid4())
                c.execute('INSERT INTO attempts(id,user_id,session_id,question_id,submission_id,answer,note,confidence,elapsed,method,result,reason,skipped_broken,uncertain,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (aid,uid,sid,qid,aid,json.dumps(work.answer,ensure_ascii=False),work.note,work.confidence,work.elapsed,method,result,reason,skip_flag,1 if work.uncertain else 0,now))
            c.execute('INSERT INTO session_submissions VALUES(?,?,?,?,?)',(sid,uid,body.submission_id,canonical,time.time()))
            c.execute('DELETE FROM drafts WHERE session_id=?',(sid,))
        attempts=[attempt_output(c,r) for r in c.execute('SELECT * FROM attempts WHERE session_id=? ORDER BY created',(sid,))]
        return {'completed':True,'attempts':attempts}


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
        ensure_session_open(c,sid)
        if json.loads(session(c,sid,uid)['filters']).get('motorcycle_stage') and not body.skipped_broken:
            raise HTTPException(409,'機車筆試請整份交卷後再檢討')
        now = time.time()
        if body.skipped_broken:
            validate_work(body)
            method, result, reason, skip_flag = 'self', 'pending', 'other', 1
            c.execute(
                'INSERT INTO question_audits(question_id, audit_status, reason, updated_at) VALUES(?,?,?,?) '
                'ON CONFLICT(question_id) DO UPDATE SET audit_status=excluded.audit_status, reason=excluded.reason, updated_at=excluded.updated_at',
                (qid, 'flagged', (body.broken_reason or '學生作答回報題目有誤・略過').strip()[:300], now),
            )
        else:
            method,result=grade_work(q,body)
            reason, skip_flag = '', 0
        aid=str(uuid.uuid4())
        c.execute('INSERT INTO attempts(id,user_id,session_id,question_id,submission_id,answer,note,confidence,elapsed,method,result,reason,skipped_broken,uncertain,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (aid,uid,sid,qid,body.submission_id,json.dumps(body.answer,ensure_ascii=False),body.note,body.confidence,body.elapsed,method,result,reason,skip_flag,1 if body.uncertain else 0,now))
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
    active_rows=[r for r in rows if not r.get('skipped_broken')]
    auto=[r for r in first.values() if r['method']=='auto']
    reasons={k:sum(r['reason']==k for r in active_rows) for k in ['concept','calculation','reading','start','other']}
    return {'unique':len(first),'attempts':len(active_rows),'correct':sum(r['result']=='correct' for r in auto),'auto_total':len(auto),
            'review':sum(r['result'] in ('wrong','partial') or bool(r.get('uncertain')) or r['confidence'] in ('unsure','guess') for r in latest.values()),
            'pending':sum(r['result']=='pending' for r in active_rows),'groups':groups,'reasons':reasons,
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
        rendered=Path(os.environ.get('STUDY_RENDERED',ROOT/'data/rendered')).resolve()
        if category=='question' and q.get('visual_materials'):
            from scripts.visual_materials import visual_problem
            if visual_problem(q,rendered):raise HTTPException(404,'題目附圖需要重新核對')
        target=(rendered/images[index]).resolve()
        if not target.is_relative_to(rendered) or not target.is_file(): raise HTTPException(404,'找不到圖片')
        return FileResponse(target)


class QuestionFeedbackCreate(BaseModel):
    session_id: str | None = None
    category: Literal[
        'question_error',
        'option_error',
        'answer_error',
        'explanation_error',
        'rendering_error',
        'other'
    ] = 'question_error'
    content: str = Field(min_length=1, max_length=5000)


@app.post('/study/api/questions/{qid}/feedback')
def create_question_feedback(qid: str, body: QuestionFeedbackCreate, uid=Depends(user)):
    cleaned_content = body.content.strip()
    if not cleaned_content:
        raise HTTPException(422, '請填寫具體回饋內容')
    sid = body.session_id.strip() if body.session_id and body.session_id.strip() else None
    now = time.time()
    fid = str(uuid.uuid4())
    with db() as c:
        question(c, qid)
        if sid:
            session(c, sid, uid)
        c.execute(
            'INSERT INTO question_feedbacks(id, user_id, session_id, question_id, category, content, status, created) VALUES(?,?,?,?,?,?,?,?)',
            (fid, uid, sid, qid, body.category, cleaned_content, 'open', now)
        )
    return {
        'id': fid,
        'user_id': uid,
        'session_id': sid,
        'question_id': qid,
        'category': body.category,
        'content': cleaned_content,
        'status': 'open',
        'created': now
    }


@app.get('/study/api/questions/{qid}/feedback')
def get_question_feedback(qid: str, uid=Depends(user)):
    with db() as c:
        question(c, qid)
        rows = c.execute(
            'SELECT * FROM question_feedbacks WHERE question_id=? AND user_id=? ORDER BY created DESC',
            (qid, uid)
        ).fetchall()
        return [dict(r) for r in rows]


if DB_PATH.resolve()==(ROOT/'data/study.db').resolve():
    from scripts.file_publication import recover_publication
    recover_publication(ROOT/'data/private/term-publication-journal.json')
init_db()
from library import install as install_library
library_access = install_library(app, db, user, ROOT)
from apcs import install as install_apcs
install_apcs(app, db, user, ROOT)
from motorcycle import install as install_motorcycle
install_motorcycle(app, db, user, unpack, question, session)
from vocab import install as install_vocab
install_vocab(app, db, user)
from study_mcp import install as install_mcp
study_mcp = install_mcp(app, db, user, ROOT, unpack, question, library_access, analytics)


@app.api_route('/study/api/app-download', methods=['GET', 'HEAD'])
@app.api_route('/study/download', methods=['GET', 'HEAD'])
def download_app():
    apk_path = ROOT / 'public/Study.apk'
    if not apk_path.exists():
        apk_path = ROOT / 'dist/Study.apk'
    if not apk_path.exists():
        raise HTTPException(404, '應用程式檔案準備中')
    return FileResponse(
        apk_path,
        media_type='application/vnd.android.package-archive',
        filename='Study.apk',
        headers={
            'Content-Disposition': 'attachment; filename="Study.apk"',
            'Cache-Control': 'no-cache',
        }
    )


@app.get('/study/{path:path}')
def frontend(path:str):
    dist=Path(os.environ.get('STUDY_DIST',ROOT/'dist')); target=(dist/path).resolve()
    if target.is_relative_to(dist.resolve()) and target.is_file():
        headers = {'Cache-Control':'public, max-age=31536000, immutable' if path.startswith('assets/') else 'no-cache'}
        if path == 'sw.js':
            headers['Service-Worker-Allowed'] = '/study/'
        return FileResponse(target, headers=headers)
    if path.startswith(('api/','assets/')): raise HTTPException(404)
    if not (dist/'index.html').exists(): raise HTTPException(503,'前端尚未建置')
    return FileResponse(dist/'index.html',headers={'Cache-Control':'no-cache'})


init_db()
if os.environ.get('STUDY_AUTO_IMPORT_CATALOG') == '1':
    import_catalog()
else:
    with db() as _startup_c:
        _has_questions = _startup_c.execute('SELECT 1 FROM question_catalog LIMIT 1').fetchone() is not None
    if not _has_questions:
        import_catalog()
