"""Isolated Vault tests: never reads or writes the production Vault."""
import hashlib
import json
import pytest
from fastapi import HTTPException
from test_api import client, auth
from notes_vault import Vault, enrich, properties, frontmatter

ID_A = '11111111-1111-4111-8111-111111111111'
ID_B = '22222222-2222-4222-8222-222222222222'

def blob_sha(content):
    raw = content.encode()
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()

class Remote:
    def __init__(self):
        self.files = {'notes/A.md': '# A\n\n[[B]]\n#crypto', 'notes/B.md': '# B\n\n[B](A.md#A)'}
        self.head = 'a' * 40
        self.calls = []
        self.blobs = {}
        self.trees = {}
        self.commits = {}
        self.fail = False
        self.race = False

    def github(self, endpoint, method='GET', payload=None):
        self.calls.append((endpoint, method, payload))
        if self.fail:
            raise HTTPException(503, 'offline')
        if '/git/ref/' in endpoint:
            return {'object': {'sha': self.head}}
        if '/git/trees/' in endpoint:
            return {'tree': [{'path':p, 'mode':'100644', 'type':'blob'} for p in self.files], 'truncated': False}
        if method == 'GET' and '/git/commits/' in endpoint:
            return {'tree': {'sha': 'tree-before'}}
        if endpoint.endswith('/git/blobs'):
            sha = blob_sha(payload['content'])
            self.blobs[sha] = payload['content']
            return {'sha': sha}
        if endpoint.endswith('/git/trees'):
            self.trees['tree-after'] = payload['tree']
            return {'sha': 'tree-after'}
        if endpoint.endswith('/git/commits'):
            sha = hashlib.sha1(json.dumps(payload).encode()).hexdigest()
            self.commits[sha] = payload
            return {'sha': sha}
        if '/git/refs/' in endpoint:
            assert payload['force'] is False
            if self.race:
                raise HTTPException(409, 'concurrent update')
            for r in self.trees[self.commits[payload['sha']]['tree']]:
                if r.get('sha', 'present') is None:
                    self.files.pop(r['path'])
                else:
                    self.files[r['path']] = r['content'] if 'content' in r else self.blobs[r['sha']]
            self.head = payload['sha']
            return {'object': {'sha': self.head}}
        raise AssertionError((endpoint, method, payload))

    def records(self, head, tree):
        return [{'name': name, 'sha': blob_sha(text), 'content': text, 'updated': '2026-10-04T00:00:00Z'} for name, text in self.files.items()], []

@pytest.fixture
def notes_config(client, monkeypatch, tmp_path):
    import notes
    root = tmp_path/'notes'
    (root/'data/private').mkdir(parents=True)
    (root/'data/private/notes-config.json').write_text(json.dumps({'owner_user_id':'1','repo':'owner/vault','folder':'notes','branch':'main'}))
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    remote = Remote()
    monkeypatch.setattr(notes, 'github', remote.github)
    monkeypatch.setattr(Vault, 'git_records', lambda v, head, tree: remote.records(head, tree))
    app = FastAPI()
    notes.install(app, client.app_module.user, root)
    c = TestClient(app)
    c.remote = remote
    c.root = root
    return c

def get(c, path):
    response = c.get('/study/api/notes' + path, headers=auth('1'))
    if path.startswith('/index'):
        import time
        for _ in range(100):
            if not response.json().get('indexing'):break
            time.sleep(.01)
            response = c.get('/study/api/notes/index' + ('?q=' + path.split('?q=')[1] if '?q=' in path else ''), headers=auth('1'))
    return response

def test_owner_and_paths(notes_config):
    c = notes_config
    for endpoint in ['', '/index', '/by-id/'+ID_A]:
        assert c.get('/study/api/notes'+endpoint).status_code == 401
        assert c.get('/study/api/notes'+endpoint, headers=auth('2')).status_code == 403
    assert not c.remote.calls
    assert {r['name'] for r in get(c, '').json()['files']} == {'notes/A.md','notes/B.md'}
    for path in ['bad.txt','.secret.md','a%5Cb.md','%2e%2e%2fescape.md','Study-Trash/a.md']:
        assert c.put('/study/api/notes/'+path, headers=auth('1'), json={'content':'x'}).status_code in (404,422)

def test_sha_and_conflict(notes_config):
    c = notes_config
    original = get(c, '/notes/A.md').json()
    r = c.put('/study/api/notes/notes/A.md', headers=auth('1'), json={'content':'# 新筆記', 'sha':original['sha']})
    assert r.status_code == 200
    assert frontmatter(r.json()['content'])[1] == '# 新筆記'
    assert r.json()['id']
    saved = c.remote.files.copy()
    r = c.put('/study/api/notes/notes/A.md', headers=auth('1'), json={'content':'lost','sha':original['sha']})
    assert r.status_code == 409 and saved == c.remote.files
    current = get(c, '/notes/A.md').json()
    assert c.put('/study/api/notes/notes/A.md',headers=auth('1'),json={'content':'# removed id','sha':current['sha']}).status_code == 422

def test_migration_is_previewed_atomic_and_reversible(notes_config):
    c = notes_config
    before = c.remote.files.copy()
    p = c.post('/study/api/notes/migration/preview',headers=auth('1')).json()
    assert c.remote.files == before
    assert len(p['report']) == 2
    assert all('[[id:' in get(c, '/migration/diff?token='+p['token']+'&path='+r['name']).json()['after'] for r in p['report'])
    c.remote.race = True
    failed = c.post('/study/api/notes/migration/apply',headers=auth('1'),json={'token':p['token']})
    assert failed.status_code == 409 and c.remote.files == before
    c.remote.race = False
    applied = c.post('/study/api/notes/migration/apply',headers=auth('1'),json={'token':p['token']})
    assert applied.status_code == 200 and applied.json()['before'] == 'a'*40
    assert applied.json()['changed'] == 2
    rows = get(c, '/index').json()['files']
    assert all(r['id'] and r['links'][0]['status']=='resolved' for r in rows)
    assert all(r['content']=='' for r in rows)
    assert get(c, '/by-id/'+rows[0]['id']).status_code == 200

def test_categories_move_trash_restore(notes_config):
    c = notes_config
    p = c.post('/study/api/notes/migration/preview',headers=auth('1')).json()
    c.post('/study/api/notes/migration/apply',headers=auth('1'),json={'token':p['token']})
    n = get(c, '/notes/A.md').json()
    r = c.put('/study/api/notes/categories/notes/A.md',headers=auth('1'),json={'sha':n['sha'],'values':['學習','密碼學','學習']})
    assert r.status_code==200
    saved = get(c, '/notes/A.md').json()
    assert set(saved['categories']) == {'密碼學','學習'}
    assert frontmatter(saved['content'])[1] == frontmatter(n['content'])[1]
    def operation(action, path, dest=''):
        return c.post('/study/api/notes/operation',headers=auth('1'),json={'head':c.remote.head,'action':action,'path':path,'destination':dest})
    assert operation('move','notes/A.md','topics/Renamed.md').status_code==200
    assert get(c, '/by-id/'+n['id']).json()['name']=='topics/Renamed.md'
    other = get(c, '/notes/B.md').json()
    assert other['links'][0]['name']=='topics/Renamed.md'
    deleted = operation('delete','topics/Renamed.md').json()
    assert get(c, '/by-id/'+n['id']).status_code==404
    assert operation('restore',deleted['name']).status_code==200
    assert get(c, '/by-id/'+n['id']).status_code==200

def test_index_fulltext_stale_and_mcp_read_does_not_mutate_cache(notes_config):
    c = notes_config
    found = get(c, '/index?q=crypto').json()['files']
    assert [n['name'] for n in found if n['match']] == ['notes/A.md']
    get(c, '/notes/A.md')
    assert get(c, '/notes/A.md').json()['content'].startswith('# A')
    c.remote.fail = True
    r = get(c, '/index?refresh=true')
    assert r.status_code==200 and r.json()['stale']
    assert c.post('/study/api/notes/migration/preview',headers=auth('1')).status_code==503

def test_frontmatter_and_link_parser():
    original = '---\n# keep comment\ntitle: Original\ntags:\n  - crypto\nstudy_categories:\n  - old\n---\n# Body\n'
    updated = properties(original, {'study_categories':['new'],'study_id':ID_A})
    assert '# keep comment\ntitle: Original\ntags:\n  - crypto' in updated
    assert frontmatter(updated)[1]=='# Body\n'
    for text in ['---\na: 1\na: 2\n---\nbody','---\nmissing end']:
        with pytest.raises(ValueError):properties(text, {'study_id':ID_A})
    rows = enrich([
        {'name':'A.md','content':properties('# A\n[[id:'+ID_B+'|B]]\n`[[Missing]]`\n```\n[[Missing2]]\n```\n[[Duplicate]]\n![[image.png]]',{'study_id':ID_A})},
        {'name':'B.md','content':properties('# B',{'study_id':ID_B})},
        {'name':'one/Duplicate.md','content':'# D'},
        {'name':'two/Duplicate.md','content':'# D'}])
    assert [l['status'] for l in rows[0]['links']]==['resolved','ambiguous']
    assert len(rows[1]['backlinks'])==1
    duplicate = enrich([{'name':'A.md','content':properties('# A',{'study_id':ID_A})},{'name':'B.md','content':properties('# B',{'study_id':ID_A})}])
    assert all('重複' in n['error'] for n in duplicate)

def test_background_migration_and_token_scope(notes_config):
    import time
    c = notes_config
    p = c.post('/study/api/notes/migration/preview',headers=auth('1')).json()
    job = c.post('/study/api/notes/migration/apply?background=true',headers=auth('1'),json={'token':p['token']}).json()['job']
    for _ in range(100):
        status = get(c, '/migration/status?job='+job).json()
        if status['state'] != 'running':break
        time.sleep(.01)
    assert status['state']=='done' and status['result']['changed']==2
    assert c.get('/study/api/notes/migration/status?job='+job,headers=auth('2')).status_code==403
    assert get(c, '/migration/status?job=wrong').status_code==404

def test_existing_unindexed_path_cannot_be_overwritten(notes_config, monkeypatch):
    c = notes_config
    original = c.remote.files.copy()
    monkeypatch.setattr(Vault, 'git_records', lambda v,head,tree: ([],[]))
    assert c.put('/study/api/notes/notes/A.md',headers=auth('1'),json={'content':'overwrite'}).status_code==409
    assert c.remote.files==original

def test_unclosed_fence_and_invalid_frontmatter_are_preserved():
    from notes_vault import visible_text
    text = 'before [[B]]\n````python\n[[Ignore]]\n```\n[[AlsoIgnore]]'
    masked = visible_text(text)
    assert len(masked)==len(text) and '[[B]]' in masked and 'Ignore' not in masked
    with pytest.raises(ValueError):properties('---\n[]\n---\nbody', {'study_id':ID_A})
    rows=enrich([{'name':'A.md','content':'[[B.md|Alias]]'},{'name':'B.md','content':'# B'}])
    assert rows[0]['links'][0]['name']=='B.md'

def test_unchanged_properties_keep_yaml_anchors_and_comments():
    text='---\nstudy_id: &note '+ID_A+' # keep\nother: *note\nstudy_categories: &category [old]\ncopy: *category\n---\nbody'
    assert properties(text, {'study_id':ID_A}) == text
    with pytest.raises(ValueError):properties(text, {'study_categories':['new']})

def test_legacy_filename_reads_and_explicit_root_creation(notes_config):
    c=notes_config
    assert get(c, '/A.md').json()['name']=='notes/A.md'
    n=get(c, '/A.md').json()
    assert c.put('/study/api/notes/A.md',headers=auth('1'),json={'sha':n['sha'],'content':'# updated legacy'}).status_code==200
    assert 'A.md' not in c.remote.files
    assert c.put('/study/api/notes/A.md?vault_root=true',headers=auth('1'),json={'content':'# root note'}).status_code==200
    assert c.remote.files['A.md'].endswith('# root note')


def test_fast_index_update_keeps_polling_until_response_contains_new_cache(tmp_path,monkeypatch):
    import notes_vault
    class ImmediateThread:
        def __init__(self,target,**kwargs):self.target=target
        def start(self):self.target()
    monkeypatch.setattr(notes_vault.threading,'Thread',ImmediateThread)
    vault=Vault(tmp_path,{'repo':'owner/vault','branch':'main'},lambda *a:None)
    result={'repo':'owner/vault','branch':'main','head':'new','checked':__import__('time').time(),
            'records':[{'name':'notes/A.md','content':'#crypto'}]}
    def update(refresh=False):vault.store(result);return result
    monkeypatch.setattr(vault,'snapshot',update)
    first=vault.public_snapshot()
    assert first['indexing'] and first['records']==[]
    second=vault.public_snapshot()
    assert not second['indexing'] and second['records']==result['records']

def test_unlinked_mentions_skip_links_code_metadata_and_keep_utf16_offsets():
    from notes_vault import unlinked_mentions
    source = '---\ntitle: RSA\n---\n# Source\n😀 RSA 與 RSACrypto\n`RSA`\n```\nRSA\n```\n[別名](RSA.md)\n[[RSA|別名]]\nhttps://example.com/RSA\n'
    rows = enrich([
        {'name': 'RSA.md', 'content': properties('# RSA', {'study_id': ID_A}), 'sha': 'a' * 40},
        {'name': 'source.md', 'content': source, 'sha': 'b' * 40},
        {'name': 'linked.md', 'content': 'RSA [[id:' + ID_A + '|RSA]]', 'sha': 'c' * 40},
        {'name': 'Study-Trash/deleted.md', 'content': 'RSA', 'sha': 'd' * 40},
    ])
    # Plain occurrences remain discoverable even if another occurrence is linked.
    result = unlinked_mentions(rows, rows[0])
    assert result['total'] == 2
    assert {m['name'] for m in result['mentions']} == {'source.md', 'linked.md'}
    mention = result['mentions'][0]
    assert mention['text'] == 'RSA' and mention['before'] == '😀 '
    assert source.encode('utf-16-le')[mention['start'] * 2:mention['end'] * 2].decode('utf-16-le') == 'RSA'
    rows[1]['content'] = 'RSA\n' * 60
    result = unlinked_mentions(rows, rows[0], limit=3)
    assert result['total'] == 61 and len(result['mentions']) == 3


def test_mentions_api_owner_scope_and_read_only(notes_config):
    c = notes_config
    c.remote.files = {'notes/RSA.md': '# RSA', 'notes/來源.md': '# Source\n😀 RSA 的用途'}
    endpoint = '/study/api/notes/mentions?path=notes/RSA.md'
    assert c.get(endpoint).status_code == 401
    assert c.get(endpoint, headers=auth('2')).status_code == 403
    result = c.get(endpoint, headers=auth('1'))
    assert result.status_code == 200
    assert result.json()['total'] == 1
    assert result.json()['mentions'][0]['name'] == 'notes/來源.md'
    assert all(method == 'GET' for _, method, _ in c.remote.calls)
    assert c.get('/study/api/notes/mentions?path=missing.md', headers=auth('1')).status_code == 404
