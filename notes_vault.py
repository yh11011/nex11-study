"""Private Markdown index and atomic Git transactions. Never checks out Vault code."""
import json
import posixpath
import re
import threading
import subprocess
import time
import uuid
from pathlib import PurePosixPath
from urllib.parse import quote, unquote

import yaml
from fastapi import HTTPException

TRASH = 'Study-Trash'
MAX_BYTES = 200000
LOCK = threading.RLock()
INDEX_STATE = {}
INDEX_STATE_LOCK = threading.Lock()
UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
FM = re.compile(r'\A---\r?\n(.*?)\r?\n(?:---|\.\.\.)(?:\r?\n|$)', re.S)
LINK = re.compile(r'(!?)\[\[([^\]\n]+)\]\]|(!?)\[([^\]\n]*)\]\(([^\s)]+)(?:\s+"[^"]*")?\)')

class UniqueLoader(yaml.SafeLoader):
    pass

def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str) or key in result:
            raise ValueError('YAML 屬性重複或鍵值不是文字')
        result[key] = loader.construct_object(value_node, deep=deep)
    return result

UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)

def valid(path, trash=False):
    parts = path.split('/')
    if (not path or len(path) > (len(TRASH) + 258 if trash and path.startswith(TRASH + '/') else 220) or '\\' in path or any(ord(c) < 32 for c in path)
            or any(p in ('', '.', '..') or p.startswith('.') for p in parts)
            or (parts[0] == TRASH and not trash) or not path.endswith('.md')):
        raise HTTPException(422, '請使用安全的 Markdown 路徑，不能包含隱藏目錄或上層路徑')
    return path

def frontmatter(content):
    match = FM.match(content)
    if not match:
        if content.startswith(('---\n', '---\r\n')):
            raise ValueError('YAML 屬性區塊未關閉')
        return {}, content, None
    try:
        meta = yaml.load(match.group(1), Loader=UniqueLoader)
        if meta is None:
            meta = {}
        if not isinstance(meta, dict):
            raise ValueError('YAML 屬性必須是鍵值表')
        return meta, content[match.end():], match
    except (yaml.YAMLError, ValueError, TypeError) as exc:
        raise ValueError('無法安全讀取 YAML 屬性') from exc

def properties(content, updates):
    """Replace only managed keys; keep all other YAML bytes and the body intact."""
    meta, body, match = frontmatter(content)
    updates = {key: value for key, value in updates.items() if key not in meta or meta[key] != value}
    if not updates:
        return content
    if match:
        raw = match.group(1)
        for key, value in updates.items():
            # Block value ends at next top-level key/comment/document end.
            pattern = re.compile(r'^' + re.escape(key) + r':[^\n]*(?:\n(?:[ \t]+[^\n]*|-[^\n]*|[ \t]*))*', re.M)
            if key in meta and not pattern.search(raw):
                raise ValueError('此 YAML 寫法無法安全更新屬性')
            block = pattern.search(raw)
            if block:
                for anchor in re.findall(r'&([A-Za-z0-9_-]+)', block.group()):
                    if re.search(r'\*' + re.escape(anchor) + r'(?![A-Za-z0-9_-])', raw):
                        raise ValueError('此分類屬性被 YAML 別名引用，請先整理完整 Markdown 屬性')
            raw = pattern.sub('', raw).strip('\r\n')
        suffix = yaml.safe_dump(updates, allow_unicode=True, sort_keys=False).rstrip()
        return '---\n' + (raw + '\n' if raw else '') + suffix + '\n---\n' + body
    return '---\n' + yaml.safe_dump(updates, allow_unicode=True, sort_keys=False) + '---\n' + body

def strings(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []

def visible_text(content):
    # Equal-length masking preserves source offsets, including unclosed fences.
    mask = lambda text: ''.join('\n' if c == '\n' else ' ' for c in text)
    result, fence = [], None
    for line in content.splitlines(keepends=True):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line.rstrip('\r\n'))
        if fence:
            result.append(mask(line))
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= fence[1] and not marker[2].strip():
                fence = None
        elif marker:
            fence = (marker[1][0], len(marker[1]))
            result.append(mask(line))
        else:
            result.append(re.sub(r'(`+)[^\n]*?\1', lambda m: mask(m.group()), line))
    return ''.join(result)

def lookup(records):
    paths, stems, ids = {}, {}, {}
    for r in records:
        paths.setdefault(r['name'].removesuffix('.md'), []).append(r)
        stems.setdefault(PurePosixPath(r['name']).stem, []).append(r)
        if r.get('id'):
            ids.setdefault(r['id'], []).append(r)
    return paths, stems, ids

def resolve(target, source, records, tables=None):
    target = unquote(target).split('|')[0].strip('<>')
    base, _, anchor = target.partition('#')
    paths, stems, ids = tables or lookup(records)
    if base.startswith('id:'):
        found = ids.get(base[3:], [])
    elif not base:
        found = paths.get(source.removesuffix('.md'), [])
    else:
        base = base.removesuffix('.md')
        rel = posixpath.normpath(posixpath.join(posixpath.dirname(source), base))
        found = paths.get(rel) or paths.get(base.lstrip('/')) or (stems.get(base, []) if '/' not in base else [])
    if len(found) == 1:
        return found[0], 'resolved', anchor
    return None, 'ambiguous' if found else 'missing', anchor

def enrich(records):
    active = [r for r in records if not r['name'].startswith(TRASH + '/')]
    for r in records:
        r['links'] = []
        r['backlinks'] = []
        try:
            meta, body, _ = frontmatter(r['content'])
            value = meta.get('study_id')
            r['id'] = value if isinstance(value, str) and UUID_RE.fullmatch(value) else None
            if value is not None and r['id'] is None:
                r['error'] = 'study_id 必須是 UUID'
            r['categories'] = strings(meta.get('study_categories'))
            r['tags'] = sorted(set(strings(meta.get('tags')) + re.findall(r'(?<![\w#])#([^\s#.,;:!?\[\](){}]+)', visible_text(body))))
            r['title'] = next(iter(re.findall(r'^#\s+(.+)$', body, re.M)), PurePosixPath(r['name']).stem)
        except ValueError as exc:
            r.update(id=None, categories=[], tags=[], title=PurePosixPath(r['name']).stem, error=str(exc))
    from collections import Counter
    counts = Counter(r['id'] for r in records if r['id'])
    tables = lookup(active)
    for r in active:
        if r['id'] and counts[r['id']] > 1:
            r['error'] = '重複 study_id，請先修正'
        try:
            _, body, _ = frontmatter(r['content'])
        except ValueError:
            continue
        for m in LINK.finditer(visible_text(body)):
            target = m.group(2) or m.group(5)
            if m.group(1) or m.group(3) or re.match(r'^(?:[a-z]+://|mailto:)', target, re.I):
                continue
            dest, status, anchor = resolve(target, r['name'], active, tables)
            # Dotted note titles can resolve; only unresolvable attachment paths are excluded.
            if not dest and not target.startswith('id:') and PurePosixPath(target.split('|')[0].split('#')[0]).suffix not in ('', '.md'):
                continue
            r['links'].append({'target': target, 'name': dest['name'] if dest else None, 'id': dest['id'] if dest else None, 'status': status, 'anchor': anchor})
            if dest:
                dest['backlinks'].append({'name': r['name'], 'id': r['id'], 'title': r['title']})
    return records


def unlinked_mentions(records, target, limit=50):
    """Match plain title/stem occurrences outside code, metadata and links."""
    names = sorted({target.get('title', ''), PurePosixPath(target['name']).stem}, key=len, reverse=True)
    names = [name for name in names if name.strip() and len(name) <= 220]
    if not names:
        return {'mentions': [], 'total': 0}
    pattern = re.compile('|'.join(re.escape(name) for name in names), re.I)
    results, total = [], 0
    for source in records:
        if source['name'] == target['name'] or source['name'].startswith(TRASH + '/') or source.get('error'):
            continue
        try:
            _, body, match = frontmatter(source['content'])
        except ValueError:
            continue
        offset = match.end() if match else 0
        visible = visible_text(body)
        mask = lambda m: ''.join('\n' if c == '\n' else ' ' for c in m.group())
        visible = LINK.sub(mask, visible)
        visible = re.sub(r'<[^>]*>|https?://[^\s<>]+', mask, visible)
        for found in pattern.finditer(visible):
            # Avoid RSA matching RSACrypto; CJK titles remain discoverable in prose.
            start, end = found.span()
            word = lambda c: c.isascii() and (c.isalnum() or c == '_')
            if (word(found[0][0]) and start and word(visible[start - 1])) or (word(found[0][-1]) and end < len(visible) and word(visible[end])):
                continue
            total += 1
            if len(results) >= limit:
                continue
            absolute_start, absolute_end = offset + start, offset + end
            results.append({
                'name': source['name'], 'title': source['title'], 'sha': source['sha'],
                'text': body[start:end],
                'before': body[max(body.rfind('\n', 0, start) + 1, start - 70):start],
                'after': body[end:min(body.find('\n', end) if '\n' in body[end:] else len(body), end + 70)],
                # Browser selection offsets count UTF-16 units, not Python code points.
                'start': len(source['content'][:absolute_start].encode('utf-16-le')) // 2,
                'end': len(source['content'][:absolute_end].encode('utf-16-le')) // 2,
            })
    return {'mentions': results, 'total': total}


class Vault:
    def __init__(self, root, cfg, github):
        self.cfg, self.github = cfg, github
        self.base = 'repos/' + cfg['repo']
        self.cache = root / 'data/private/notes-index.json'
        self.preview = root / 'data/private/notes-migration.json'
        self.git_dir = root / 'data/private/notes-vault.git'

    def head(self):
        return self.github(self.base + '/git/ref/heads/' + quote(self.cfg['branch'], safe=''))['object']['sha']

    def snapshot(self, refresh=False):
        with LOCK:
            cached = None
            try:
                cached = json.loads(self.cache.read_text())
                if cached.get('repo') != self.cfg['repo'] or cached.get('branch') != self.cfg['branch']:
                    cached = None
            except (OSError, ValueError):
                pass
            if cached and not refresh and time.time() - cached['checked'] < 15:
                return cached
            try:
                head = self.head()
                if cached and cached['head'] == head and 'paths' in cached:
                    cached.update(checked=time.time(), stale=False)
                    self.store(cached)
                    return cached
                tree = self.github(self.base + '/git/trees/' + head + '?recursive=1')
                if tree.get('truncated'):
                    raise HTTPException(503, 'Vault 檔案清單超過 GitHub 上限，索引未更新')
                records, warnings = self.git_records(head, tree)
                result = {'repo': self.cfg['repo'], 'branch': self.cfg['branch'], 'head': head, 'checked': time.time(), 'stale': False, 'warning': '\n'.join(warnings), 'records': enrich(records), 'paths': {r['path']: r.get('mode', '100644') for r in tree['tree']}}
                self.store(result)
                return result
            except HTTPException as exc:
                if cached and exc.status_code == 503:
                    return {**cached, 'stale': True, 'warning': exc.detail}
                raise

    def public_snapshot(self, refresh=False):
        key = (str(self.cache), self.cfg['repo'], self.cfg['branch'])
        try:
            cached = json.loads(self.cache.read_text())
            if cached.get('repo') != self.cfg['repo'] or cached.get('branch') != self.cfg['branch']:
                cached = None
        except (OSError, ValueError):
            cached = None
        with INDEX_STATE_LOCK:
            state = INDEX_STATE.setdefault(key, {'running': False, 'warning': ''})
            indexing = state['running']
            if not state['running'] and (refresh or not cached or time.time() - cached['checked'] >= 15):
                state['running'] = True
                indexing = True  # This response still uses the pre-update cache.
                state['warning'] = ''
                def update():
                    try:
                        result = self.snapshot(refresh=True)
                        state['warning'] = result.get('warning', '') if result.get('stale') else ''
                    except HTTPException as exc:
                        state['warning'] = str(exc.detail)
                    except Exception:
                        state['warning'] = '索引更新失敗，請稍後重新同步'
                    finally:
                        state['running'] = False
                threading.Thread(target=update, daemon=True).start()
            result = cached or {'repo': self.cfg['repo'], 'branch': self.cfg['branch'], 'head': '', 'records': [], 'checked': 0}
            return {**result, 'indexing': indexing, 'stale': bool(state['warning']), 'warning': state['warning'] or result.get('warning', '')}

    def git(self, *args, input=None, binary=False):
        command = ['/usr/bin/git', '-c', 'credential.helper=!/usr/bin/gh auth git-credential',
                   '-c', 'core.hooksPath=/dev/null', '--git-dir=' + str(self.git_dir), *args]
        try:
            result = subprocess.run(command, input=input, capture_output=True, text=not binary, timeout=180,
                                    env={**__import__('os').environ, 'GIT_TERMINAL_PROMPT': '0'})
        except (OSError, subprocess.TimeoutExpired):
            raise HTTPException(503, 'Vault Git 快取暫時無法更新')
        if result.returncode:
            raise HTTPException(503, 'Vault Git 快取讀取失敗，請稍後重試')
        return result.stdout

    def git_records(self, head, tree):
        self.git_dir.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.git_dir.exists():
            self.git('init', '--bare', str(self.git_dir))
            self.git_dir.chmod(0o700)
            self.git('remote', 'add', 'origin', 'https://github.com/' + self.cfg['repo'] + '.git')
        remote = self.git('remote', 'get-url', 'origin').strip()
        expected = 'https://github.com/' + self.cfg['repo'] + '.git'
        if remote != expected:
            self.git('remote', 'set-url', 'origin', expected)
        # A bare repository has no worktree, and Vault hooks/config are never imported.
        self.git('fetch', '--no-tags', 'origin', self.cfg['branch'])
        self.git('cat-file', '-e', head + '^{commit}')
        items, warnings = [], []
        for item in tree['tree']:
            path = item['path']
            if item['type'] != 'blob' or item.get('mode') == '120000' or not path.endswith('.md'):
                continue
            try:
                valid(path, trash=True)
            except HTTPException:
                continue
            if item.get('size', 0) > MAX_BYTES:
                warnings.append(path + '：超過文字大小上限')
                continue
            items.append(item)
        dates = {}
        date = ''
        for line in self.git('log', '--format=__STUDY_DATE__%cI', '--name-only', head, '--').splitlines():
            if line.startswith('__STUDY_DATE__'):
                date = line[len('__STUDY_DATE__'):]
            elif line and line not in dates:
                dates[line] = date
        data = self.git('cat-file', '--batch', input=('\n'.join(r['sha'] for r in items) + '\n').encode(), binary=True) if items else b''
        records, offset = [], 0
        for item in items:
            end = data.index(b'\n', offset)
            header = data[offset:end].decode().split()
            if len(header) != 3 or header[1] != 'blob':
                raise HTTPException(503, 'Vault Git 物件不完整')
            size = int(header[2])
            raw = data[end + 1:end + 1 + size]
            offset = end + 2 + size
            try:
                content = raw.decode('utf-8')
            except UnicodeError:
                warnings.append(item['path'] + '：不是 UTF-8 文字')
                continue
            if size > MAX_BYTES:
                continue
            records.append({'name': item['path'], 'sha': item['sha'], 'content': content,
                            'updated': dates.get(item['path'], '')})
        return records, warnings

    def store(self, data):
        self.cache.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temp = self.cache.with_suffix('.tmp')
        temp.write_text(json.dumps(data, ensure_ascii=False))
        temp.chmod(0o600)
        temp.replace(self.cache)

    def commit(self, changes, head, message):
        if any(content is not None and len(content.encode()) > MAX_BYTES for content in changes.values()):
            raise HTTPException(422, '更新後筆記超過 UTF-8 大小上限')
        if self.head() != head:
            raise HTTPException(409, 'Vault 已更新，請重新讀取後再操作；草稿仍保留')
        parent = self.github(self.base + '/git/commits/' + head)
        entries = []
        for path, content in changes.items():
            entry = {'path': path, 'mode': '100644', 'type': 'blob'}
            if content is None:
                entry['sha'] = None
            else:
                entry['content'] = content
            entries.append(entry)
        tree = self.github(self.base + '/git/trees', 'POST', {'base_tree': parent['tree']['sha'], 'tree': entries})
        commit = self.github(self.base + '/git/commits', 'POST', {'message': message, 'tree': tree['sha'], 'parents': [head]})
        self.github(self.base + '/git/refs/heads/' + quote(self.cfg['branch'], safe=''), 'PATCH', {'sha': commit['sha'], 'force': False})
        # Rebuild incrementally on next request, retaining cache for network failures.
        try:
            cached = json.loads(self.cache.read_text())
            cached['checked'] = 0
            self.store(cached)
        except (OSError, ValueError):
            pass
        return commit['sha']

    def migration(self):
        snap = self.snapshot(refresh=True)
        if snap['stale']:
            raise HTTPException(503, '請先恢復 GitHub 連線再產生遷移預覽')
        records = [dict(r) for r in snap['records'] if not r['name'].startswith(TRASH + '/')]
        for r in records:
            if not r.get('error') and not r['id']:
                r['id'] = str(uuid.uuid4())
        for r in records:
            if r.get('error'):
                continue
            try:
                r['_updated'] = properties(r['content'], {'study_id': r['id']})
                if len(r['_updated'].encode()) > MAX_BYTES:
                    raise ValueError('加入 ID 後超過文字大小上限')
            except ValueError as exc:
                r['error'] = str(exc)
        tables = lookup(records)
        def converted(r):
            updated = r['_updated']
            _, body, match = frontmatter(updated)
            offset = match.end() if match else 0
            replacements, unresolved = [], []
            for m in LINK.finditer(visible_text(body)):
                target = m.group(2) or m.group(5)
                if m.group(1) or m.group(3) or re.match(r'^(?:[a-z]+://|mailto:)', target, re.I):
                    continue
                dest, status, anchor = resolve(target, r['name'], records, tables)
                if status != 'resolved' or not dest.get('id') or dest.get('error'):
                    if PurePosixPath(target.split('|')[0].split('#')[0]).suffix in ('', '.md'):
                        unresolved.append(target)
                    continue
                label = (target.split('|', 1)[1] if '|' in target else target.split('#')[0]) if m.group(2) else m.group(4)
                label = (label or dest['title']).replace(']', '').replace('|', '')
                link = '[[id:' + dest['id'] + ('#' + anchor if anchor else '') + '|' + label + ']]'
                if link != body[m.start():m.end()]:
                    replacements.append((offset + m.start(), offset + m.end(), link))
            for start, end, link in reversed(replacements):
                updated = updated[:start] + link + updated[end:]
            return updated, len(replacements), unresolved

        # A skipped target must not acquire incoming ID links before its ID is persisted.
        while True:
            candidates = {r['name']: converted(r) for r in records if not r.get('error')}
            oversized = [r for r in records if r['name'] in candidates and len(candidates[r['name']][0].encode()) > MAX_BYTES]
            if not oversized:
                break
            for r in oversized:
                r['error'] = '連結轉換後超過文字大小上限'
        changes, report = {}, []
        for r in records:
            if r.get('error'):
                report.append({'name': r['name'], 'error': r['error'], 'links': 0})
                continue
            updated, count, unresolved = candidates[r['name']]
            if updated != r['content']:
                changes[r['name']] = updated
                report.append({'name': r['name'], 'id': r['id'], 'links': count, 'unresolved': unresolved, 'before': r['content'], 'after': updated})
            elif unresolved:
                report.append({'name': r['name'], 'links': 0, 'unresolved': unresolved})
        token = str(uuid.uuid4())
        payload = {'repo': self.cfg['repo'], 'branch': self.cfg['branch'], 'token': token, 'head': snap['head'], 'changes': changes, 'report': report, 'created': time.time()}
        self.preview.write_text(json.dumps(payload, ensure_ascii=False))
        self.preview.chmod(0o600)
        return {**{k: v for k, v in payload.items() if k not in ('changes', 'report')}, 'report': [{**{k: v for k, v in r.items() if k not in ('before', 'after')}, 'changed': 'after' in r} for r in report]}
