"""Versioned, access-controlled APCS bank and persistent Python judging queue."""
import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from typing import Literal

from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def init_schema(c):
    c.executescript('''
    CREATE TABLE IF NOT EXISTS apcs_versions (
      id TEXT PRIMARY KEY, problem_id TEXT NOT NULL, content TEXT NOT NULL, active INTEGER NOT NULL);
    CREATE UNIQUE INDEX IF NOT EXISTS apcs_active ON apcs_versions(problem_id) WHERE active=1;
    CREATE TABLE IF NOT EXISTS apcs_drafts (
      user_id TEXT NOT NULL, problem_id TEXT NOT NULL, code TEXT NOT NULL, revision INTEGER NOT NULL,
      updated REAL NOT NULL, PRIMARY KEY(user_id,problem_id));
    CREATE TABLE IF NOT EXISTS apcs_submissions (
      id TEXT PRIMARY KEY, user_id TEXT NOT NULL, request_id TEXT NOT NULL, version_id TEXT NOT NULL,
      mode TEXT NOT NULL, code TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '',
      state TEXT NOT NULL, result TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL,
      started REAL, finished REAL, runtime TEXT NOT NULL DEFAULT '',
      FOREIGN KEY(version_id) REFERENCES apcs_versions(id), UNIQUE(user_id,request_id));
    CREATE INDEX IF NOT EXISTS apcs_queue ON apcs_submissions(state,created);
    CREATE INDEX IF NOT EXISTS apcs_history ON apcs_submissions(user_id,version_id,created);
    CREATE TABLE IF NOT EXISTS apcs_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    ''')


def validate_bank(bank, private):
    seen = set()
    for p in bank['problems']:
        if p['id'] in seen or not p['body'].strip():
            raise ValueError('Duplicate ID or empty statement')
        seen.add(p['id'])
        if p['kind'] not in ('concept', 'coding') or not p.get('owner_user_id'):
            raise ValueError('Missing kind or explicit owner')
        if not p.get('sources') or not all(s.get('url') and len(s.get('sha256', '')) == 64 for s in p['sources']):
            raise ValueError('Missing source evidence')
        for asset in p.get('assets', []):
            path = (private / asset['path']).resolve()
            if not path.is_relative_to(private.resolve()) or not path.is_file():
                raise ValueError('Missing or unsafe asset')
            if hashlib.sha256(path.read_bytes()).hexdigest() != asset['sha256']:
                raise ValueError('Asset checksum mismatch')
        if p['kind'] == 'concept':
            if len(p.get('options', [])) < 2 or p.get('correct') not in p['options']:
                raise ValueError('Invalid concept answer')
        else:
            for case in p.get('samples', []) + p.get('tests', []):
                if not isinstance(case.get('input'), str) or not isinstance(case.get('output'), str):
                    raise ValueError('Invalid test case')
            if p.get('judge_ready') and (not p.get('tests') or not p.get('test_review') or not p.get('solution')):
                raise ValueError('Judging requires reviewed tests and reference solution')
            if p.get('comparator', 'tokens') not in ('tokens', 'lines'):
                raise ValueError('Unsupported comparator')


def import_bank(c, bank, private):
    validate_bank(bank, private)
    c.execute('UPDATE apcs_versions SET active=0')
    for p in bank['problems']:
        c.execute('INSERT INTO apcs_versions VALUES(?,?,?,1) ON CONFLICT(id) DO UPDATE SET active=1',
                  (digest(p), p['id'], encoded(p)))
    c.execute("INSERT OR REPLACE INTO apcs_meta VALUES('inventory',?)", (encoded(bank.get('inventory', {})),))


def allowed(p, uid):
    return p.get('visibility') == 'public' or str(p.get('owner_user_id')) == str(uid)


PUBLIC_FIELDS = ('id', 'kind', 'title', 'exam', 'number', 'topic', 'body', 'options', 'choices', 'samples',
                 'judge_ready', 'judge_label', 'content_status', 'language', 'limits', 'solution_url')
APCS_LEVELS = ('初級', '中級', '中高級', '高級')


def problem_level(p):
    if p.get('kind') == 'concept':
        return '觀念'
    if p.get('level') in APCS_LEVELS:
        return p['level']
    title = str(p.get('title') or '')
    for lv in ('中高級', '初級', '中級', '高級'):
        if lv in title:
            return lv
    exam = str(p.get('exam') or '')
    if exam.endswith('-b'):
        return '初級'
    if exam.endswith('-mh'):
        return '中高級'
    if exam.endswith('-m'):
        return '中級'
    if exam.endswith('-h'):
        return '高級'
    return {1: '初級', 2: '中級', 3: '中高級', 4: '高級'}.get(p.get('number'), '未分級')


def public_problem(row):
    p = json.loads(row['content'])
    out = {k: p[k] for k in PUBLIC_FIELDS if k in p}
    out['level'] = problem_level(p)
    out['version'] = row['id']
    out['sources'] = [{'url': s['url'], 'label': s.get('label', '題目來源')} for s in p['sources']]
    out['assets'] = [{'index': i, 'name': a.get('name', '題目附圖')} for i, a in enumerate(p.get('assets', []))]
    return out


class Submission(BaseModel):
    request_id: str = Field(min_length=8, max_length=100)
    version: str
    mode: Literal['sample', 'judge', 'concept']
    code: str = Field(default='', max_length=65536)
    answer: str = Field(default='', max_length=10000)

    @field_validator('code', 'answer')
    @classmethod
    def no_nul_bytes(cls, v: str) -> str:
        if '\x00' in v:
            raise ValueError('輸入不可包含空位元組（NUL）或二進位內容')
        return v


class Draft(BaseModel):
    code: str = Field(max_length=65536)
    revision: int = Field(ge=0)

    @field_validator('code')
    @classmethod
    def no_nul_bytes(cls, v: str) -> str:
        if '\x00' in v:
            raise ValueError('程式碼不可包含空位元組（NUL）或二進位內容')
        return v


def install(app, db, user, root):
    private = Path(os.environ.get('STUDY_LIBRARY_DIR', str(root / 'data/private')))
    with db() as c:
        init_schema(c)

    def get(c, pid, uid, version=None):
        if version:
            row = c.execute('SELECT * FROM apcs_versions WHERE problem_id=? AND id=?', (pid, version)).fetchone()
        else:
            row = c.execute('SELECT * FROM apcs_versions WHERE problem_id=? AND active=1', (pid,)).fetchone()
        if not row or not allowed(json.loads(row['content']), uid):
            raise HTTPException(404, '找不到題目或無存取權限')
        return row

    def history(c, uid, pid):
        return [submission_out(r) for r in c.execute('''SELECT s.* FROM apcs_submissions s JOIN apcs_versions v
          ON v.id=s.version_id WHERE s.user_id=? AND v.problem_id=? ORDER BY s.created DESC LIMIT 30''', (uid, pid))]

    def submission_out(row):
        return {**{k: row[k] for k in ('id', 'mode', 'state', 'created', 'finished', 'version_id', 'runtime')},
                'result': json.loads(row['result'])}

    @app.get('/study/api/apcs/problems')
    def problems(uid=Depends(user)):
        with db() as c:
            rows = [r for r in c.execute('SELECT * FROM apcs_versions WHERE active=1') if allowed(json.loads(r['content']), uid)]
            progress = {r['problem_id']: dict(r) for r in c.execute('''SELECT v.problem_id, count(*) AS attempts,
              max(CASE WHEN s.state='done' AND s.mode IN ('judge','concept') AND json_extract(s.result,'$.verdict')='AC'
              THEN 1 ELSE 0 END) AS solved FROM apcs_submissions s JOIN apcs_versions v ON v.id=s.version_id
              WHERE s.user_id=? GROUP BY v.problem_id''', (uid,))}
            result = []
            for row in rows:
                p = public_problem(row)
                result.append({k: v for k, v in p.items() if k not in ('body', 'options', 'samples', 'assets')})
                result[-1]['progress'] = progress.get(p['id'], {'attempts': 0, 'solved': 0})
            inventory = c.execute("SELECT value FROM apcs_meta WHERE key='inventory'").fetchone()
            # Inventory contains source metadata only, but remains scoped to bank readers.
            return {'problems': sorted(result, key=lambda p: (p['exam'], p['id']), reverse=True),
                    'inventory': json.loads(inventory[0]) if rows and inventory else {}}

    @app.get('/study/api/apcs/problems/{pid}')
    def problem(pid: str, uid=Depends(user)):
        with db() as c:
            row = get(c, pid, uid)
            draft = c.execute('SELECT code,revision FROM apcs_drafts WHERE user_id=? AND problem_id=?', (uid, pid)).fetchone()
            return {**public_problem(row), 'draft': dict(draft) if draft else {'code': '', 'revision': 0},
                    'history': history(c, uid, pid)}

    @app.put('/study/api/apcs/problems/{pid}/draft')
    def save(pid: str, body: Draft, uid=Depends(user)):
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            get(c, pid, uid)
            current = c.execute('SELECT revision FROM apcs_drafts WHERE user_id=? AND problem_id=?', (uid, pid)).fetchone()
            if (current[0] if current else 0) != body.revision:
                raise HTTPException(409, '草稿已在其他視窗更新；請先重新載入並保留本機內容')
            c.execute('INSERT OR REPLACE INTO apcs_drafts VALUES(?,?,?,?,?)', (uid, pid, body.code, body.revision + 1, time.time()))
            return {'revision': body.revision + 1}

    @app.get('/study/api/apcs/problems/{pid}/assets/{index}')
    def asset(pid: str, index: int, uid=Depends(user)):
        with db() as c:
            p = json.loads(get(c, pid, uid)['content'])
        assets = p.get('assets', [])
        if index < 0 or index >= len(assets):
            raise HTTPException(404)
        a = assets[index]
        path = (private / a['path']).resolve()
        if not path.is_relative_to(private.resolve()) or not path.is_file():
            raise HTTPException(404)
        if hashlib.sha256(path.read_bytes()).hexdigest() != a['sha256']:
            raise HTTPException(503, '附圖完整性檢查失敗')
        return FileResponse(path, headers={'Cache-Control': 'private, no-store'})

    @app.get('/study/api/apcs/problems/{pid}/solution')
    def solution(pid: str, uid=Depends(user)):
        with db() as c:
            p = json.loads(get(c, pid, uid)['content'])
        return {'solution': p.get('solution', ''), 'correct': p.get('correct'), 'url': p.get('solution_url')}

    @app.post('/study/api/apcs/problems/{pid}/submissions')
    def submit(pid: str, body: Submission, uid=Depends(user)):
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row = get(c, pid, uid, body.version)
            p = json.loads(row['content'])
            prior = c.execute('SELECT * FROM apcs_submissions WHERE user_id=? AND request_id=?', (uid, body.request_id)).fetchone()
            if prior:
                if any(prior[k] != v for k, v in [('version_id', body.version), ('mode', body.mode), ('code', body.code), ('answer', body.answer)]):
                    raise HTTPException(409, '相同提交識別碼不可更換內容')
                return submission_out(prior)
            if not row['active']:
                raise HTTPException(409, '題目已更新，請重新載入後提交')
            if (p['kind'] == 'concept') != (body.mode == 'concept'):
                raise HTTPException(422, '作答模式不符')
            result = {}
            if body.mode == 'concept':
                if body.answer not in p['options']:
                    raise HTTPException(422, '請選擇一個選項')
                result = {'verdict': 'AC' if body.answer == p['correct'] else 'WA', 'correct': p['correct'], 'explanation': p.get('solution', '')}
            else:
                if not body.code.strip():
                    raise HTTPException(422, '請輸入 Python 程式')
                if body.mode == 'judge' and not p.get('judge_ready'):
                    raise HTTPException(409, '此題測資尚待核對，目前僅提供範例試跑')
                if not p.get('samples'):
                    raise HTTPException(409, '此題尚無可試跑的範例')
                heartbeat = c.execute("SELECT value FROM apcs_meta WHERE key='worker'").fetchone()
                if not heartbeat or time.time() - json.loads(heartbeat[0])['time'] > 150:
                    raise HTTPException(503, '評測服務暫時無法使用，程式草稿仍可保存')
                if c.execute("SELECT count(*) FROM apcs_submissions WHERE user_id=? AND state IN ('queued','running')", (uid,)).fetchone()[0] >= 2:
                    raise HTTPException(429, '已有兩筆待處理提交，請稍候')
                if c.execute("SELECT count(*) FROM apcs_submissions WHERE state IN ('queued','running')").fetchone()[0] >= 50:
                    raise HTTPException(429, '評測佇列已滿，請稍後再試')
            sid = uuid.uuid4().hex
            now = time.time()
            c.execute('''INSERT INTO apcs_submissions(id,user_id,request_id,version_id,mode,code,answer,state,result,created,finished)
              VALUES(?,?,?,?,?,?,?,?,?,?,?)''', (sid, uid, body.request_id, body.version, body.mode, body.code, body.answer,
              'done' if result else 'queued', encoded(result), now, now if result else None))
            return submission_out(c.execute('SELECT * FROM apcs_submissions WHERE id=?', (sid,)).fetchone())

    @app.get('/study/api/apcs/submissions/{sid}')
    def submission(sid: str, uid=Depends(user)):
        with db() as c:
            row = c.execute('SELECT * FROM apcs_submissions WHERE id=? AND user_id=?', (sid, uid)).fetchone()
            if not row:
                raise HTTPException(404)
            p = c.execute('SELECT content FROM apcs_versions WHERE id=?', (row['version_id'],)).fetchone()
            if not allowed(json.loads(p[0]), uid):
                raise HTTPException(404)
            return {**submission_out(row), 'code': row['code'], 'answer': row['answer']}
