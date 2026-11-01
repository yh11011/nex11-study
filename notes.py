"""Owner-only Markdown Vault API. GitHub credentials never reach the browser."""
import json
import subprocess
import uuid
import threading

MIGRATION_JOBS = {}
JOB_LOCK = threading.Lock()
from urllib.parse import quote
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from notes_vault import Vault, LOCK, TRASH, MAX_BYTES, valid, properties, frontmatter

class NoteWrite(BaseModel):
    content: str = Field(max_length=MAX_BYTES)
    sha: str | None = Field(default=None, max_length=64, pattern=r'^[a-f0-9]{40,64}$')

class Categories(BaseModel):
    sha: str
    values: list[str] = Field(max_length=50)

class Operation(BaseModel):
    action: str
    path: str
    destination: str = ''
    head: str

class MigrationApply(BaseModel):
    token: str

def github(endpoint, method='GET', payload=None):
    args = ['/usr/bin/gh', 'api', endpoint, '--method', method, '-H', 'Accept: application/vnd.github+json']
    if payload is not None:
        args += ['--input', '-']
    try:
        r = subprocess.run(args, input=json.dumps(payload) if payload is not None else None, text=True, capture_output=True, timeout=180 if method=='POST' and endpoint.endswith('/git/trees') else 30)
    except (subprocess.TimeoutExpired, OSError):
        raise HTTPException(503, 'GitHub 暫時無法連線，請保留本機草稿後重試')
    if r.returncode:
        if 'HTTP 409' in r.stderr or 'HTTP 422' in r.stderr:
            raise HTTPException(409, 'GitHub 版本已變更或檔名已存在；請讀取最新版本後合併，草稿已保留')
        if 'HTTP 404' in r.stderr:
            raise HTTPException(404, '找不到筆記')
        raise HTTPException(503, 'GitHub 同步失敗，請稍後重試；本機草稿仍保留')
    return json.loads(r.stdout)

def install(app, user, root):
    def settings(uid):
        p = root / 'data/private/notes-config.json'
        if not p.exists():
            raise HTTPException(503, '筆記同步目錄尚未設定')
        cfg = json.loads(p.read_text())
        if uid != cfg['owner_user_id']:
            raise HTTPException(403, '此 Vault 僅供擁有者使用')
        return cfg

    def vault(uid):
        return Vault(root, settings(uid), github)

    def current(v):
        snap = v.snapshot(refresh=True)
        if snap['stale']:
            raise HTTPException(503, 'GitHub 連線失敗，暫停寫入；草稿仍保留')
        return snap

    def record(snap, path):
        r = next((r for r in snap['records'] if r['name'] == path), None)
        if not r:
            raise HTTPException(404, '找不到筆記')
        return r

    def destination_available(snap, path):
        paths = snap.get('paths', {})
        if path in paths or any(paths.get('/'.join(path.split('/')[:i])) not in (None, '040000') for i in range(1, len(path.split('/')))):
            raise HTTPException(409, '目的路徑已存在或其上層不是資料夾')

    @app.get('/study/api/notes/index')
    def index(refresh: bool = False, q: str = '', uid=Depends(user)):
        snap = vault(uid).public_snapshot(refresh)
        return {**{k: v for k, v in snap.items() if k not in ('records', 'paths')}, 'files': [{**r, 'content': '', 'match': not q or q.casefold() in (r['name'] + ' ' + r['content']).casefold()} for r in snap['records']]}

    @app.get('/study/api/notes/mentions')
    def mentions(path: str, uid=Depends(user)):
        from notes_vault import unlinked_mentions
        snap = vault(uid).snapshot()
        target = record(snap, valid(path))
        if target.get('error'):
            raise HTTPException(422, target['error'])
        return {**unlinked_mentions(snap['records'], target), 'stale': snap.get('stale', False)}

    @app.get('/study/api/notes/by-id/{note_id}')
    def by_id(note_id: str, uid=Depends(user)):
        rows = [r for r in vault(uid).snapshot()['records'] if r['id'] == note_id and not r['name'].startswith(TRASH + '/')]
        if len(rows) != 1:
            raise HTTPException(409 if rows else 404, '筆記 ID 重複' if rows else '找不到筆記')
        return rows[0]

    @app.post('/study/api/notes/migration/preview')
    def migration_preview(uid=Depends(user)):
        with LOCK:
            return vault(uid).migration()

    @app.get('/study/api/notes/migration/diff')
    def migration_diff(token: str, path: str, uid=Depends(user)):
        v = vault(uid)
        try:
            preview = json.loads(v.preview.read_text())
        except (OSError, ValueError):
            raise HTTPException(409, '請重新產生遷移預覽')
        if token != preview['token'] or preview.get('repo') != v.cfg['repo'] or preview.get('branch') != v.cfg['branch']:
            raise HTTPException(409, '預覽已更換，請重新確認')
        row = next((r for r in preview['report'] if r['name'] == path), None)
        if not row:
            raise HTTPException(404, '找不到預覽項目')
        return row

    @app.post('/study/api/notes/migration/apply')
    def migration_apply(body: MigrationApply, background: bool = False, uid=Depends(user)):
        v = vault(uid)
        if background:
            job_path = root / 'data/private/notes-migration-job.json'
            key = str(job_path)
            with JOB_LOCK:
                if key in MIGRATION_JOBS:
                    return {'job': MIGRATION_JOBS[key]}
                job_id = str(uuid.uuid4())
                MIGRATION_JOBS[key] = job_id
                def store_job(data):
                    temp = job_path.with_suffix('.tmp')
                    temp.write_text(json.dumps({'job': job_id, 'repo': v.cfg['repo'], 'branch': v.cfg['branch'], **data}))
                    temp.chmod(0o600)
                    temp.replace(job_path)
                store_job({'state': 'running'})
                def execute():
                    try:
                        result = migration_apply(body, False, uid)
                        store_job({'state': 'done', 'result': result})
                    except HTTPException as exc:
                        store_job({'state': 'failed', 'error': str(exc.detail)})
                    except Exception:
                        store_job({'state': 'failed', 'error': '遷移未完成，請重新核對 Vault 版本與預覽'})
                    finally:
                        with JOB_LOCK:
                            MIGRATION_JOBS.pop(key, None)
                threading.Thread(target=execute, daemon=True).start()
                return {'job': job_id}
        with LOCK:
            v = vault(uid)
            try:
                preview = json.loads(v.preview.read_text())
            except (OSError, ValueError):
                raise HTTPException(409, '請先產生遷移預覽')
            if preview['token'] != body.token or preview.get('repo') != v.cfg['repo'] or preview.get('branch') != v.cfg['branch']:
                raise HTTPException(409, '預覽已更換，請重新確認')
            if not preview['changes']:
                return {'changed': 0, 'commit': preview['head']}
            commit = v.commit(preview['changes'], preview['head'], 'Study: assign stable note IDs and migrate links')
            v.preview.unlink(missing_ok=True)
            return {'changed': len(preview['changes']), 'before': preview['head'], 'commit': commit}

    @app.get('/study/api/notes/migration/status')
    def migration_status(job: str, uid=Depends(user)):
        v = vault(uid)
        job_path = root / 'data/private/notes-migration-job.json'
        try:
            data = json.loads(job_path.read_text())
        except (OSError, ValueError):
            raise HTTPException(404, '找不到遷移工作')
        if data['job'] != job or data['repo'] != v.cfg['repo'] or data['branch'] != v.cfg['branch']:
            raise HTTPException(404, '找不到遷移工作')
        if data['state'] == 'running' and str(job_path) not in MIGRATION_JOBS:
            return {**data, 'state': 'failed', 'error': '服務重啟中斷回報，請先檢查 GitHub 提交，再重新產生預覽；不要重複套用舊預覽'}
        return data

    @app.post('/study/api/notes/operation')
    def operation(body: Operation, uid=Depends(user)):
        with LOCK:
            v = vault(uid)
            snap = current(v)
            if snap['head'] != body.head:
                raise HTTPException(409, 'Vault 已更新，請重新整理後再操作')
            source = valid(body.path, trash=body.action == 'restore')
            r = record(snap, source)
            if body.action == 'delete':
                destination = TRASH + '/' + str(uuid.uuid4()) + '/' + source
            elif body.action == 'restore' and source.startswith(TRASH + '/'):
                if not body.destination and len(source.split('/', 2)) < 3:
                    raise HTTPException(422, '此垃圾桶項目需要指定恢復路徑')
                destination = valid(body.destination or source.split('/', 2)[2])
            elif body.action == 'move':
                destination = valid(body.destination)
                if any(l.get('name') == source and not l['target'].startswith('id:') for item in snap['records'] for l in item.get('links', [])):
                    raise HTTPException(409, '仍有舊路徑連結指向此筆記，請先預覽並導入固定 ID，再搬移')
            else:
                raise HTTPException(422, '不支援此檔案操作')
            destination_available(snap, destination)
            if any(o['name'] == destination for o in snap['records']):
                raise HTTPException(409, '目的檔案已存在')
            content = r['content']
            if r.get('error'):
                raise HTTPException(422, r['error'])
            if not r['id']:
                content = properties(content, {'study_id': str(uuid.uuid4())})
            commit = v.commit({source: None, destination: content}, snap['head'], 'Study: ' + body.action + ' ' + source)
            return {'name': destination, 'commit': commit}

    @app.put('/study/api/notes/categories/{path:path}')
    def categories(path: str, body: Categories, uid=Depends(user)):
        with LOCK:
            v = vault(uid)
            snap = current(v)
            r = record(snap, valid(path))
            if body.sha != r['sha']:
                raise HTTPException(409, '筆記已更新，請重新讀取後整理分類')
            if r.get('error'):
                raise HTTPException(422, r['error'])
            values = sorted(set(s.strip() for s in body.values if s.strip()))
            if any(len(s) > 80 or any(ord(c) < 32 for c in s) for s in values):
                raise HTTPException(422, '分類名稱過長或含控制字元')
            try:
                content = properties(r['content'], {'study_id': r['id'] or str(uuid.uuid4()), 'study_categories': values})
            except ValueError as exc:
                raise HTTPException(422, str(exc))
            commit = v.commit({path: content}, snap['head'], 'Study: categories ' + path)
            return {'commit': commit, 'values': values}

    @app.get('/study/api/notes')
    def listing(uid=Depends(user)):
        snap = vault(uid).snapshot()
        return {'repo': snap['repo'], 'folder': '/', 'branch': snap['branch'], 'files': [{'name': r['name'], 'sha': r['sha']} for r in snap['records'] if not r['name'].startswith(TRASH + '/')]}

    @app.get('/study/api/notes/{path:path}')
    def read(path: str, uid=Depends(user)):
        v = vault(uid)
        snap = v.snapshot()
        path = valid(path)
        if '/' not in path and not any(r['name'] == path for r in snap['records']):
            legacy = v.cfg.get('folder', '').strip('/') + '/' + path
            if any(r['name'] == legacy for r in snap['records']):
                path = valid(legacy)
        return dict(record(snap, path))

    @app.put('/study/api/notes/{path:path}')
    def write(path: str, body: NoteWrite, vault_root: bool = False, uid=Depends(user)):
        with LOCK:
            path = valid(path)
            if len(body.content.encode()) > MAX_BYTES:
                raise HTTPException(422, '筆記超過 UTF-8 大小上限')
            v = vault(uid)
            snap = current(v)
            if not vault_root and '/' not in path and not any(r['name'] == path for r in snap['records']):
                folder = v.cfg.get('folder', '').strip('/')
                if folder:
                    path = valid(folder + '/' + path)
            r = next((r for r in snap['records'] if r['name'] == path), None)
            if not r:
                destination_available(snap, path)
            if (r and r['sha'] != body.sha) or (not r and body.sha):
                raise HTTPException(409, 'GitHub 版本已變更或檔名已存在；請讀取最新版本後合併，草稿已保留')
            try:
                meta, _, _ = frontmatter(body.content)
                note_id = (r or {}).get('id') or meta.get('study_id') or str(uuid.uuid4())
                from notes_vault import UUID_RE
                if not isinstance(note_id, str) or not UUID_RE.fullmatch(note_id):
                    raise ValueError('study_id 必須是 UUID')
                if r and r.get('error') and r.get('id'):
                    raise ValueError(r['error'])
                if r and r.get('id') and meta.get('study_id') != r['id']:
                    raise ValueError('不可移除或變更既有 study_id')
                if any(o.get('id') == note_id and o['name'] != path for o in snap['records']):
                    raise ValueError('study_id 已被其他筆記使用')
                content = properties(body.content, {'study_id': note_id})
            except ValueError as exc:
                raise HTTPException(422, str(exc))
            commit = v.commit({path: content}, snap['head'], 'Study notes: ' + path)
            sha = __import__('hashlib').sha1(b'blob ' + str(len(content.encode())).encode() + b'\0' + content.encode()).hexdigest()
            return {'name': path, 'id': note_id, 'sha': sha, 'content': content, 'commit': commit, 'synced': True}

    return {'listing': listing, 'read': read, 'vault': vault, 'write': write, 'categories': categories, 'operation': operation, 'migration_preview': migration_preview, 'migration_diff': migration_diff, 'migration_apply': migration_apply, 'migration_status': migration_status}
