import importlib
import json
import os
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jose import jwt


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('STUDY_DB',str(tmp_path/'study.db'))
    monkeypatch.setenv('JWT_SECRET_KEY','study-isolated-test-secret-not-production')
    import app
    importlib.reload(app)
    with TestClient(app.app) as client:
        client.app_module=app
        yield client


def auth(uid='1001',expires=600):
    return {'Authorization':'Bearer '+jwt.encode({'sub':uid,'exp':int(time.time())+expires},os.environ['JWT_SECRET_KEY'],algorithm='HS256')}


def start(c,**kwargs):
    r=c.post('/study/api/sessions',headers=auth(),json={'subject':'數學 A','count':20,**kwargs})
    assert r.status_code==200,r.text
    sid=r.json()['id']
    return c.get('/study/api/sessions/'+sid,headers=auth()).json()


def submit(c,s,q,answer,**kw):
    return c.post(f"/study/api/sessions/{s['id']}/attempts/{q['id']}",headers=auth(),json={'answer':answer,'submission_id':str(uuid.uuid4()),**kw})


def private(c,qid):
    with c.app_module.db() as d:return c.app_module.question(d,qid)


def test_auth_and_source_protection(client):
    assert client.get('/study/api/catalog').status_code==401
    assert client.get('/study/api/catalog',headers=auth(expires=-1)).status_code==401
    assert client.get('/study/data/catalog.json').status_code in (200,503) # SPA, never private catalog
    r=client.get('/study/api/questions',headers=auth())
    assert r.status_code==200
    for q in r.json():
        assert not {'answer','correct','answer_images','answer_page'} & q.keys()
        assert q['status']=='ready'
        assert q['images']==[]
    q=r.json()[0]
    assert client.get(f"/study/api/media/{q['id']}/answer/0",headers=auth()).status_code==403
    assert client.get(f"/study/api/media/{q['id']}/question/0").status_code==401
    # Practice prompts are text-only; original question-page media is not
    # published even to an authenticated learner.
    assert client.get(f"/study/api/media/{q['id']}/question/0",headers=auth()).status_code==404


def test_grading_idempotency_and_user_isolation(client):
    s=start(client);q=next(q for q in s['questions'] if q['kind']=='multiple')
    expected=private(client,q['id'])['correct']
    payload={'answer':list(reversed(expected)),'submission_id':str(uuid.uuid4())}
    url=f"/study/api/sessions/{s['id']}/attempts/{q['id']}"
    a=client.post(url,headers=auth(),json=payload)
    assert a.status_code==200,a.text
    assert a.json()['result']=='correct'
    assert client.post(url,headers=auth(),json=payload).json()['id']==a.json()['id']
    assert client.post(url,headers=auth(),json={**payload,'answer':['5']}).status_code==409
    assert client.get('/study/api/sessions/'+s['id'],headers=auth('1002')).status_code==404
    assert client.patch('/study/api/attempts/'+a.json()['id'],headers=auth('1002'),json={'reason':'other'}).status_code==404
    assert client.patch('/study/api/attempts/'+a.json()['id'],headers=auth(),json={'result':'wrong'}).status_code==422
    with client.app_module.db() as d:assert d.execute('SELECT count(*) FROM attempts').fetchone()[0]==1
    s2=start(client,year=112);q2=next(x for x in s2['questions'] if x['id']==q['id'])
    assert submit(client,s2,q2,expected[:-1]).json()['result']=='wrong'
    a=client.get('/study/api/analytics',headers=auth()).json()
    assert a['unique']==1 and a['correct']==1 and a['attempts']==2


def test_draft_revision_pending_self_and_empty_answer(client):
    s=start(client);q=next(q for q in s['questions'] if q['kind']=='written')
    url=f"/study/api/sessions/{s['id']}/drafts/{q['id']}"
    draft={'answer':'紙上計算 1/2','note':'計算筆記','revision':0}
    assert client.put(url,headers=auth(),json=draft).json()['revision']==1
    assert client.put(url,headers=auth(),json=draft).status_code==409
    s2=client.get('/study/api/sessions/'+s['id'],headers=auth()).json()
    assert s2['drafts'][q['id']]['note']=='計算筆記'
    assert submit(client,s,q,'').status_code==422
    a=submit(client,s,q,'1/2').json()
    assert a['method']=='self' and a['result']=='pending'
    assert client.put(url,headers=auth(),json={**draft,'revision':1}).status_code==409
    updated=client.patch('/study/api/attempts/'+a['id'],headers=auth(),json={'result':'partial','reason':'calculation'})
    assert updated.status_code==200
    stats=client.get('/study/api/analytics',headers=auth()).json()
    assert stats['auto_total']==0 and stats['groups'][0]['self']['partial']==1
    assert stats['review']==1 and stats['reasons']['calculation']==1


def test_answerless_choice_is_recorded_not_automatically_marked_wrong(client):
    # The catalog contains answerless choices.  They must retain their choice
    # controls and produce a self/pending attempt, never an invented verdict.
    created=client.post('/study/api/sessions',headers=auth(),json={'subject':'國語文','count':20}).json()
    session=client.get('/study/api/sessions/'+created['id'],headers=auth()).json()
    q=next(item for item in session['questions'] if item['kind'] in ('single','multiple') and item['grading']=='record')
    result=submit(client,session,q,[q['options'][0]]).json()
    assert result['method']=='self' and result['result']=='pending'


def test_import_catalog_quarantines_a_structurally_bad_ready_item(client,tmp_path,monkeypatch):
    app=client.app_module
    bad={
        'source_id':'safety-bad-1','subject':'國語文','year':114,'number':'16',
        'kind':'single','grading':'record','concept':'測試','body':'16. (D)。此為答案解析。',
        'options':list('ABCD'),'correct':[],'images':[],'page':1,'source':'fixture.pdf',
        'status':'ready','text_status':'usable',
    }
    catalog=tmp_path/'catalog.json';catalog.write_text(json.dumps({'questions':[bad]}),encoding='utf-8')
    monkeypatch.setattr(app,'CATALOG_PATH',catalog)
    app.import_catalog()
    with app.db() as d:
        row=d.execute("SELECT status,content FROM question_versions WHERE source_id=?",('safety-bad-1',)).fetchone()
    assert row['status']=='disputed'
    assert '匯入檢查未通過' in json.loads(row['content'])['issue']


def test_single_multiple_validation_and_small_pool(client):
    s=start(client,subject='物理',year=113)
    q=next(q for q in s['questions'] if q['number']=='13')
    assert q['kind']=='multiple'
    assert submit(client,s,q,['D']).json()['result']=='correct'
    single=next(q for q in s['questions'] if q['kind']=='single')
    assert submit(client,s,single,['A','B']).status_code==422
    assert submit(client,s,single,['Z']).status_code==422
    assert submit(client,s,single,'A').status_code==422
    allq=client.get('/study/api/questions?subject=物理&year=113',headers=auth()).json()
    assert len(s['questions'])==20
    assert len({q['id'] for q in s['questions']})==20
    assert len(allq)>=20
    assert client.post('/study/api/sessions',headers=auth(),json={'subject':'化學','concept':'不存在','count':5}).status_code==422


def test_exam_number_catalog_and_session_filter(client):
    catalog=client.get('/study/api/catalog',headers=auth()).json()
    school=[s for s in catalog['subjects'] if s['name']!='APCS']
    assert all(s['exams']==[1] for s in school)
    assert next(s for s in catalog['subjects'] if s['name']=='APCS')['exams']==[]
    questions=client.get('/study/api/questions?subject=數學%20A&exam=1',headers=auth()).json()
    assert questions and all(q['exam']==1 for q in questions)
    assert client.get('/study/api/questions?subject=數學%20A&exam=2',headers=auth()).json()==[]
    session=start(client,exam=1)
    assert session['filters']['exam']==1 and all(q['exam']==1 for q in session['questions'])
    assert client.post('/study/api/sessions',headers=auth(),json={'subject':'數學 A','exam':2,'count':5}).status_code==422


def test_weak_threshold_review_and_recommendation(client):
    s=start(client,subject='化學',concept='氧化還原與反應式平衡')
    qs=[q for q in s['questions'] if q['kind']!='written'][:5]
    assert len(qs)==5
    for i,q in enumerate(qs):
        correct=private(client,q['id'])['correct']
        wrong=next(v for v in q['options'] if v not in correct)
        assert submit(client,s,q,correct if i<3 else [wrong]).status_code==200
        stats=client.get('/study/api/analytics',headers=auth()).json()
        assert stats['groups'][0]['state']==('insufficient' if i<4 else 'weak')
    assert stats['groups'][0]['rate']==60
    rec=start(client,subject='化學',mode='recommended')
    assert rec['questions'][0]['source_id'] not in {q['source_id'] for q in qs}
    review=start(client,subject='化學',mode='review')
    assert len(review['questions'])==2


def test_import_repeat_and_version_history(client,tmp_path,monkeypatch):
    app=client.app_module;s=start(client);q=s['questions'][0]
    a=submit(client,s,q,['1']).json()
    app.import_catalog()
    with app.db() as d:n=d.execute('SELECT count(*) FROM question_versions').fetchone()[0]
    app.import_catalog()
    with app.db() as d:assert d.execute('SELECT count(*) FROM question_versions').fetchone()[0]==n
    cat=json.loads(app.CATALOG_PATH.read_text());item=next(x for x in cat['questions'] if x['source_id']==q['source_id']);item['body'] += '\n修訂題幹測試'
    path=tmp_path/'catalog.json';path.write_text(json.dumps(cat));monkeypatch.setattr(app,'CATALOG_PATH',path);app.import_catalog()
    old=client.get('/study/api/history',headers=auth()).json()[0]
    assert old['question']['body']==q['body'] and old['id']==a['id']
    new=next(x for x in client.get('/study/api/questions',headers=auth()).json() if x['source_id']==q['source_id'])
    assert new['id']!=q['id'] and new['body'].endswith('修訂題幹測試')


def test_catalog_complete_and_media_exists(client):
    catalog=json.loads(client.app_module.CATALOG_PATH.read_text())
    assert len(catalog['papers'])==25
    assert len({q['source_id'] for q in catalog['questions']})==len(catalog['questions'])
    assert len(catalog['questions'])==838
    assert {q['subject'] for q in catalog['questions']} == {'國語文','英語文','數學 A','數學 B','物理','化學','地科','歷史','公民','APCS'}
    for q in catalog['questions']:
        assert q['answer'] and q['concept'] and q['body']
        assert all((client.app_module.ROOT/'data/rendered'/p).exists() for p in q['images'])
        assert all((client.app_module.ROOT/'data/rendered'/p).exists() for p in q.get('answer_images',[]))
        if q.get('crop_rects') and isinstance(q.get('answer_page'),int):
            assert all(r[0]<q['answer_page'] for r in q['crop_rects'])
        if q['status']=='ready' and q['kind']!='written':assert set(q['correct'])<=set(q['options'])
    disputed={q['source_id'] for q in catalog['questions'] if q['status']!='ready'}
    assert 'physics-112-10' in disputed and 'chemistry-114-非選1-3' in disputed


def test_apcs_is_fully_answerable_in_study(client):
    questions=client.get('/study/api/questions?subject=APCS',headers=auth()).json()
    assert len(questions)==24
    assert all(q['kind'] in ('single','multiple') and q['options'] and not q['images'] for q in questions)
    assert all('http://' not in q['body'] and 'https://' not in q['body'] for q in questions)
    session=start(client,subject='APCS')
    question=session['questions'][0]
    correct=private(client,question['id'])['correct']
    attempt=submit(client,session,question,correct).json()
    assert attempt['method']=='auto' and attempt['result']=='correct'


def test_all_subject_written_answer_page_is_protected_then_revealed(client):
    headers=auth()
    session_id=client.post('/study/api/sessions',headers=headers,json={'subject':'數學 B','year':112,'count':20}).json()['id']
    created=client.get(f'/study/api/sessions/{session_id}',headers=headers).json()
    question=next(q for q in created['questions'] if q['kind']=='written')
    assert question['subject']=='數學 B' and question['kind']=='written'
    assert client.get(f"/study/api/media/{question['id']}/answer/0",headers=headers).status_code==403
    attempt=client.post(f"/study/api/sessions/{created['id']}/attempts/{question['id']}",headers=headers,json={
        'submission_id':'all-subject-written-1','answer':'紙筆作答完成','note':'','confidence':'sure','elapsed':12
    }).json()
    assert attempt['method']=='self' and attempt['reference_images']
    assert client.get(f"/study/api/media/{question['id']}/answer/0",headers=headers).status_code==200

def test_login_forwards_to_existing_nex_auth(client,monkeypatch):
    class Reply:
        status_code=200
        def json(self):return {'access_token':'test-token','user':{'username':'nex-user'}}
    calls=[]
    def post(url,**kwargs):calls.append((url,kwargs));return Reply()
    monkeypatch.setattr(client.app_module.httpx,'post',post)
    r=client.post('/study/api/login',json={'username_or_email':'nex-user','password':'test-password'})
    assert r.status_code==200 and r.json()['user']['username']=='nex-user'
    assert calls[0][0]==client.app_module.AUTH_URL+'/login'
    assert calls[0][1]['json']['username_or_email']=='nex-user'
