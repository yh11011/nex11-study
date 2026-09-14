from test_api import client,auth

def test_public_papers_and_private_answers(client):
    rows=client.get('/study/api/library?track=gsat').json()
    assert len(rows)==35
    q=rows[0]
    assert q['assets'] and all(a['visibility']=='public' for a in q['assets'])
    assert client.get(f"/study/api/library/{q['id']}/files/0").content.startswith(b'%PDF-')
    assert client.get(f"/study/api/library/{q['id']}/files/1").status_code==404
    assert client.get(f"/study/api/library/{q['id']}/files/1",headers=auth('2')).status_code==404
    assert client.get(f"/study/api/library/{q['id']}/files/1",headers=auth('1')).status_code==200
    assert client.get('/study/api/library?track=gsat',headers=auth(expires=-1)).status_code==401

def test_ctf_owner_and_no_spoilers(client):
    assert client.get('/study/api/library?track=ctf').json()==[]
    assert client.get('/study/api/library?track=ctf',headers=auth('2')).json()==[]
    rows=client.get('/study/api/library?track=ctf',headers=auth('1')).json()
    assert len(rows)==277
    q=next(r for r in rows if r['assets'])
    assert not {'flag_hashes','solution','source_path','owner_user_id'} & q.keys()
    for url in [f"/study/api/library/{q['id']}",f"/study/api/library/{q['id']}/files/0"]:
        assert client.get(url,headers=auth('2')).status_code==404
    assert client.get(f"/study/api/library/{q['id']}/files/-1",headers=auth('1')).status_code==404
    assert client.post(f"/study/api/library/{q['id']}/solution",headers=auth('2')).status_code==404

def test_progress_isolation_and_flag(client):
    rows=client.get('/study/api/library?track=gsat').json();iid=rows[0]['id']
    assert client.put(f'/study/api/library/{iid}/progress',headers=auth('1'),json={'note':'private','minutes':5}).status_code==200
    assert client.get(f'/study/api/library/{iid}',headers=auth('2')).json()['progress'] is None
    assert client.get(f'/study/api/library/{iid}',headers=auth('1')).json()['progress']['note']=='private'
    rows=client.get('/study/api/library?track=ctf',headers=auth('1')).json();q=next(r for r in rows if r['can_grade'])
    assert client.post(f"/study/api/library/{q['id']}/flag",headers=auth('1'),json={'flag':'wrong-test-flag'}).json()=={'correct':False}
    assert client.post(f"/study/api/library/{q['id']}/solution",headers=auth('1')).status_code==200
    assert client.get(f"/study/api/library/{q['id']}",headers=auth('1')).json()['progress']['revealed']==1
