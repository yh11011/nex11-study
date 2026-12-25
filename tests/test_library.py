from test_api import client,auth

def test_public_papers_and_private_answers(client):
    rows=client.get('/study/api/library?track=gsat',headers=auth('2')).json()
    assert len(rows)==35
    q=rows[0]
    assert q['assets'] and all(a['visibility']=='public' for a in q['assets'])
    assert client.get(f"/study/api/library/{q['id']}/files/0",headers=auth('2')).content.startswith(b'%PDF-')
    assert client.get(f"/study/api/library/{q['id']}/files/1").status_code==401
    assert client.get(f"/study/api/library/{q['id']}/files/1",headers=auth('2')).status_code==404
    assert client.get(f"/study/api/library/{q['id']}/files/1",headers=auth('1')).status_code==200
    assert client.get('/study/api/library?track=gsat',headers=auth(expires=-1)).status_code==401

def test_ctf_owner_and_no_spoilers(client):
    assert client.get('/study/api/library?track=ctf').status_code==401
    assert client.get('/study/api/library?track=ctf',headers=auth('2')).json()==[]
    rows=client.get('/study/api/library?track=ctf',headers=auth('1')).json()
    assert len(rows)==289
    assert len([i for i in rows if i["id"].startswith("edu-")])==12
    q=next(r for r in rows if r['assets'])
    assert not {'flag_hashes','solution','source_path','owner_user_id'} & q.keys()
    for url in [f"/study/api/library/{q['id']}",f"/study/api/library/{q['id']}/files/0"]:
        assert client.get(url,headers=auth('2')).status_code==404
    assert client.get(f"/study/api/library/{q['id']}/files/-1",headers=auth('1')).status_code==404
    assert client.post(f"/study/api/library/{q['id']}/solution",headers=auth('2')).status_code==404

def test_progress_isolation_and_flag(client):
    rows=client.get('/study/api/library?track=gsat',headers=auth('2')).json();iid=rows[0]['id']
    assert client.put(f'/study/api/library/{iid}/progress',headers=auth('1'),json={'note':'private','minutes':5}).status_code==200
    assert client.get(f'/study/api/library/{iid}',headers=auth('2')).json()['progress'] is None
    assert client.get(f'/study/api/library/{iid}',headers=auth('1')).json()['progress']['note']=='private'
    rows=client.get('/study/api/library?track=ctf',headers=auth('1')).json();q=next(r for r in rows if r['can_grade'] and r['readiness']=='ready')
    assert client.post(f"/study/api/library/{q['id']}/flag",headers=auth('1'),json={'flag':'wrong-test-flag'}).json()=={'correct':False}
    assert client.post(f"/study/api/library/{q['id']}/solution",headers=auth('1')).status_code==200
    assert client.get(f"/study/api/library/{q['id']}",headers=auth('1')).json()['progress']['revealed']==1

def test_login_and_dynamic_visibility(client):
    assert client.get('/study/api/access').json()=={'authenticated':False,'gsat':False,'ctf':False}
    assert client.get('/study/api/access',headers=auth('2')).json()=={'authenticated':True,'gsat':True,'ctf':False}
    assert client.get('/study/api/access',headers=auth('1')).json()['ctf'] is True
    assert client.get('/study/api/library?track=gsat').status_code==401

def test_obligatory_rsa_downloads_and_grading(client):
    import math,json
    iid='csaw2025-crypto-obligatory-rsa'
    q=client.get('/study/api/library/'+iid,headers=auth('1')).json()
    assert q['readiness']=='ready' and q['can_grade']
    assert 'ct1 =' in q['description'] and '\nd1 =' not in q['description']
    a=next(a for a in q['assets'] if a['name']=='obligatory-rsa-parameters.json')
    r=client.get(f"/study/api/library/{iid}/files/{a['index']}",headers=auth('1'))
    params=json.loads(r.content);assert set(params)=={'n1','n2','e','ct1','ct2'}
    p=math.gcd(params['n1'],params['n2']);answers=[]
    for n,ct in [('n1','ct1'),('n2','ct2')]:
        d=pow(params['e'],-1,(p-1)*(params[n]//p-1));m=pow(params[ct],d,params[n]);answers.append(m.to_bytes((m.bit_length()+7)//8,'big').decode())
    assert answers[0]==answers[1]
    assert client.post(f'/study/api/library/{iid}/flag',headers=auth('1'),json={'flag':answers[0]}).json()['correct']

def test_all_ctf_assets_and_readiness(client):
    import hashlib,json
    items=json.loads((client.app_module.ROOT/'data/private/ctf.json').read_text())
    assert len(items)==277
    for i in items:
        assert i['readiness'] in ('ready','setup','blocked')
        if i['readiness']=='ready':assert not i['blockers'] and i['mode']=='offline'
        if i['readiness']=='blocked':assert i['blockers']
        for a in i['assets']:
            p=client.app_module.ROOT/'data/private'/a['path']
            assert p.is_file() and p.stat().st_size>0
            assert hashlib.sha256(p.read_bytes()).hexdigest()==a['sha256']
    blocked=next(i for i in items if i['readiness']=='blocked')
    assert client.post('/study/api/library/'+blocked['id']+'/flag',headers=auth('1'),json={'flag':'anything'}).status_code==409
    assert next(i for i in items if i['id']=='nyu-2021q-web-scp_terminal')['mode']=='service'
    for iid in ['nyu-2019f-msc-alive','nyu-2018f-msc-leaked_flag']:
        assert '[旗標已隱藏]' not in next(i for i in items if i['id']==iid)['description']


def test_owner_only_gsat_hides_menu_and_direct_routes(client,tmp_path):
    import json
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from library import install
    private=tmp_path/'data/private';private.mkdir(parents=True)
    item={'id':'restricted-paper','track':'gsat','visibility':'owner','owner_user_id':'1','assets':[{'name':'paper.pdf','path':'paper.pdf','visibility':'public'}]}
    (private/'gsat.json').write_text(json.dumps([item]));(private/'paper.pdf').write_bytes(b'%PDF-test')
    app=FastAPI();install(app,client.app_module.db,client.app_module.user,tmp_path)
    c=TestClient(app)
    assert not c.get('/study/api/access',headers=auth('2')).json()['gsat']
    assert c.get('/study/api/access',headers=auth('1')).json()['gsat']
    assert c.get('/study/api/library?track=gsat',headers=auth('2')).json()==[]
    assert c.get('/study/api/library/restricted-paper',headers=auth('2')).status_code==404
    assert c.get('/study/api/library/restricted-paper/files/0',headers=auth('2')).status_code==404


def test_term_answer_labels_follow_evidence_and_remain_owner_only(client,tmp_path):
    import copy,json
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from library import install
    private=tmp_path/'data/private';private.mkdir(parents=True)
    rows=[]
    for status in ('unconfirmed','not_supplied','source_attached'):
        rows.append({'id':status,'track':'term','visibility':'owner','owner_user_id':'1',
                     'answer_status':status,'answer_page_hints':[2],
                     'assets':[{'name':'完整原卷（含來源所附答案）','visibility':'owner','path':'paper.pdf'}]})
    before=copy.deepcopy(rows);(private/'term.json').write_text(json.dumps(rows))
    app=FastAPI();install(app,client.app_module.db,client.app_module.user,tmp_path);c=TestClient(app)
    result=c.get('/study/api/library?track=term',headers=auth('1')).json()
    assert result[0]['assets'][0]['name']=='完整原卷（答案範圍待核對）'
    assert result[0]['material_flags']==['原卷答案範圍尚待核對']
    assert result[1]['assets'][0]['name']=='完整原卷（來源未附答案）'
    assert result[1]['material_flags']==['來源未附答案或評分原則，仍待補件']
    assert result[2]['assets'][0]['name']=='完整原卷（含來源所附答案）'
    assert result[2]['material_flags']==[]
    assert c.get('/study/api/library?track=term',headers=auth('2')).json()==[]
    assert c.get('/study/api/library/not_supplied',headers=auth('2')).status_code==404
    assert json.loads((private/'term.json').read_text())==before


def test_progress_compare_and_save_preserves_newer_content_and_allows_lost_reply_retry(client):
    iid = client.get('/study/api/library?track=gsat', headers=auth('1')).json()[0]['id']
    url = f'/study/api/library/{iid}/progress'
    first = {'status': 'working', 'note': 'first', 'minutes': 5, 'base': None}
    newer = {'status': 'done', 'note': 'newer', 'minutes': 10, 'base': {k: first[k] for k in ('status', 'note', 'minutes')}}
    assert client.put(url, headers=auth('1'), json=first).status_code == 200
    assert client.put(url, headers=auth('1'), json=first).status_code == 200
    assert client.put(url, headers=auth('1'), json=newer).status_code == 200
    assert client.put(url, headers=auth('1'), json=first).status_code == 409
    saved = client.get(f'/study/api/library/{iid}', headers=auth('1')).json()['progress']
    assert (saved['note'], saved['minutes'], saved['status']) == ('newer', 10, 'done')
    assert client.put(url, headers=auth('2'), json=first).status_code == 200
    assert client.get(f'/study/api/library/{iid}', headers=auth('1')).json()['progress']['note'] == 'newer'


def test_progress_empty_row_from_solution_does_not_conflict_with_first_note(client):
    q = next(q for q in client.get('/study/api/library?track=ctf', headers=auth('1')).json() if q['readiness'] == 'ready')
    assert client.post(f"/study/api/library/{q['id']}/solution", headers=auth('1')).status_code == 200
    assert client.put(f"/study/api/library/{q['id']}/progress", headers=auth('1'), json={'note': 'after reading', 'base': None}).status_code == 200
    saved = client.get(f"/study/api/library/{q['id']}", headers=auth('1')).json()['progress']
    assert saved['note'] == 'after reading' and saved['revealed'] == 1
