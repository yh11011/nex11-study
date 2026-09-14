import json
import pytest
from fastapi import HTTPException
from test_api import client,auth

@pytest.fixture
def notes_config(client,monkeypatch,tmp_path):
    import notes
    root=tmp_path/'notes';(root/'data/private').mkdir(parents=True)
    (root/'data/private/notes-config.json').write_text(json.dumps({'owner_user_id':'1','repo':'owner/vault','folder':'notes','branch':'main'}))
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app=FastAPI();notes.install(app,client.app_module.user,root)
    return TestClient(app)

def test_owner_and_paths(notes_config,monkeypatch):
    import notes
    calls=[]
    def fake(*a,**kw):calls.append(a);return []
    monkeypatch.setattr(notes,'github',fake)
    c=notes_config
    assert c.get('/study/api/notes').status_code==401
    assert c.get('/study/api/notes',headers=auth('2')).status_code==403
    assert not calls
    assert c.get('/study/api/notes',headers=auth('1')).status_code==200
    for path in ['bad.txt','.secret.md','a%5Cb.md','%2e%2e%2fescape.md']:
        assert c.put('/study/api/notes/'+path,headers=auth('1'),json={'content':'x'}).status_code in (404,422)

def test_sha_and_conflict(notes_config,monkeypatch):
    import notes,base64
    calls=[]
    def fake(endpoint,method='GET',payload=None):
        calls.append(payload)
        if payload.get('sha')=='b'*40:raise HTTPException(409,'conflict')
        return {'content':{'sha':'c'*40},'commit':{'sha':'d'*40}}
    monkeypatch.setattr(notes,'github',fake)
    c=notes_config
    r=c.put('/study/api/notes/test.md',headers=auth('1'),json={'content':'# 筆記','sha':'a'*40})
    assert r.status_code==200 and calls[0]['sha']=='a'*40
    assert base64.b64decode(calls[0]['content']).decode()=='# 筆記'
    assert c.put('/study/api/notes/test.md',headers=auth('1'),json={'content':'lost','sha':'b'*40}).status_code==409
