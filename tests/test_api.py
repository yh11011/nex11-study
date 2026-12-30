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
        if q['images']:
            for index in range(len(q['images'])):
                image=client.get(f"/study/api/media/{q['id']}/question/{index}",headers=auth())
                assert image.status_code==200 and image.content.startswith(b'\x89PNG')
    q=r.json()[0]
    assert client.get(f"/study/api/media/{q['id']}/answer/0",headers=auth()).status_code==403
    assert client.get(f"/study/api/media/{q['id']}/question/0").status_code==401
    # Text-only questions do not acquire unverified original-page media.
    assert client.get(f"/study/api/media/{q['id']}/question/0",headers=auth()).status_code==404


def test_grading_idempotency_and_user_isolation(client):
    s=start(client,concept='三角函數圖形與週期');q=next(q for q in s['questions'] if q['kind']=='multiple')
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
    s2=start(client,year=112,concept='三角函數圖形與週期');q2=next(x for x in s2['questions'] if x['id']==q['id'])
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


def test_answerless_choice_is_excluded_from_practice_and_catalog(client):
    # Answerless choice questions (grading='record' or empty correct) must never
    # enter ready practice sessions or question listings.
    rows = client.get('/study/api/questions?subject=國語文&limit=200', headers=auth()).json()
    for q in rows:
        if q['kind'] in ('single', 'multiple'):
            assert q['grading'] != 'record'
            assert private(client, q['id']).get('correct')
    created = client.post('/study/api/sessions', headers=auth(), json={'subject': '國語文', 'count': 20}).json()
    session = client.get('/study/api/sessions/' + created['id'], headers=auth()).json()
    for q in session['questions']:
        if q['kind'] in ('single', 'multiple'):
            assert q['grading'] != 'record'
            assert private(client, q['id']).get('correct')


def test_flagged_question_is_excluded_from_all_ready_endpoints(client):
    app = client.app_module
    rows = client.get('/study/api/questions?subject=數學%20A&limit=50', headers=auth()).json()
    target = rows[0]
    paper_id = target.get('paper_id')
    before_cat = next(s for s in client.get('/study/api/catalog', headers=auth()).json()['subjects'] if s['name'] == '數學 A')['ready']
    with app.db() as d:
        d.execute(
            "INSERT INTO question_audits(question_id, audit_status, reason, updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(question_id) DO UPDATE SET audit_status='flagged', reason=excluded.reason",
            (target['id'], 'flagged', '回歸測試標記', time.time()),
        )
    after_rows = client.get('/study/api/questions?subject=數學%20A&limit=200', headers=auth()).json()
    assert not any(q['id'] == target['id'] for q in after_rows)
    after_cat = next(s for s in client.get('/study/api/catalog', headers=auth()).json()['subjects'] if s['name'] == '數學 A')['ready']
    assert after_cat == before_cat - 1
    if paper_id:
        paper_qs = client.get(f'/study/api/questions?paper_id={paper_id}&limit=200', headers=auth()).json()
        assert not any(q['id'] == target['id'] for q in paper_qs)
        r = client.post('/study/api/sessions', headers=auth(), json={'mode': 'paper', 'paper_id': paper_id})
        if r.status_code == 200:
            s = client.get('/study/api/sessions/' + r.json()['id'], headers=auth()).json()
            assert not any(q['id'] == target['id'] for q in s['questions'])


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
    school=[s for s in catalog['subjects'] if s['name'] not in ('APCS', '地理')]
    assert all(1 in s['exams'] for s in school)
    geo=next(s for s in catalog['subjects'] if s['name']=='地理')
    assert 2 in geo['exams'] and 3 in geo['exams'] and 1 not in geo['exams']
    assert next(s for s in catalog['subjects'] if s['name']=='APCS')['exams']==[]
    questions=client.get('/study/api/questions?subject=數學%20A&exam=1',headers=auth()).json()
    assert questions and all(q['exam']==1 for q in questions)
    q2=client.get('/study/api/questions?subject=數學%20A&exam=2',headers=auth()).json()
    assert q2 and all(q['exam']==2 for q in q2)
    session=start(client,exam=1)
    assert session['filters']['exam']==1 and all(q['exam']==1 for q in session['questions'])
    session2=start(client,exam=2)
    assert session2['filters']['exam']==2 and all(q['exam']==2 for q in session2['questions'])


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
    visible = client.get('/study/api/questions',headers=auth()).json()
    if item.get('quality_review'):
        assert not any(x['source_id'] == q['source_id'] for x in visible)
        with app.db() as d:
            row = d.execute('SELECT status FROM question_versions WHERE source_id=? AND active=1', (q['source_id'],)).fetchone()
        assert row['status'] == 'disputed'
    else:
        new=next(x for x in visible if x['source_id']==q['source_id'])
        assert new['id']!=q['id'] and new['body'].endswith('修訂題幹測試')


def test_catalog_complete_and_media_exists(client):
    catalog=json.loads(client.app_module.CATALOG_PATH.read_text())
    assert len(catalog['papers'])>=25
    assert len({q['source_id'] for q in catalog['questions']})==len(catalog['questions'])
    assert len({q.get('original_source_id', q['source_id']) for q in catalog['questions']})>=838
    assert {'國語文','英語文','數學 A','數學 B','物理','化學','地科','歷史','公民','APCS'}.issubset({q['subject'] for q in catalog['questions']})
    for q in catalog['questions']:
        assert q['concept'] and q['body']
        if not q['answer']:
            # A source without a reviewed key must stay quarantined, rather
            # than acquiring an invented answer merely to satisfy completeness.
            assert q['status'] != 'ready' and not q['correct']
            assert q.get('grading') in ('record', 'self')
        assert all((Path(os.environ.get('STUDY_RENDERED',client.app_module.ROOT/'data/rendered'))/p).exists() for p in q['images'])
        assert all((Path(os.environ.get('STUDY_RENDERED',client.app_module.ROOT/'data/rendered'))/p).exists() for p in q.get('answer_images',[]))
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
    assert attempt['method']=='self' and attempt['reference']
    expected = 200 if attempt['reference_images'] else 404
    assert client.get(f"/study/api/media/{question['id']}/answer/0",headers=headers).status_code==expected
    assert 'answer' not in question and 'explanation' not in question
    if question.get('content_origin'):
        assert attempt['reference_images'] == []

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


def test_guest_login_flow(client):
    r1=client.post('/study/api/guest-login')
    assert r1.status_code==200
    b1=r1.json()
    assert 'access_token' in b1 and b1['token_type']=='bearer'
    assert b1['user']['role']=='guest'
    assert b1['user']['username']=='訪客'
    assert b1['user']['id'].startswith('guest_')

    token=b1['access_token']
    guest_headers={'Authorization':f'Bearer {token}'}

    # Verify guest token works on protected endpoints
    me=client.get('/study/api/me',headers=guest_headers).json()
    assert me['role']=='guest'
    assert me['username']=='訪客'
    assert me['id']==b1['user']['id']

    access=client.get('/study/api/access',headers=guest_headers).json()
    assert access['authenticated'] is True

    cat=client.get('/study/api/catalog',headers=guest_headers)
    assert cat.status_code==200

    # Start a practice session as guest
    s_res=client.post('/study/api/sessions',headers=guest_headers,json={'subject':'數學 A','count':5})
    assert s_res.status_code==200
    sid=s_res.json()['id']
    session=client.get(f'/study/api/sessions/{sid}',headers=guest_headers).json()
    qid=session['questions'][0]['id']

    # Submit an answer as guest
    correct=private(client,qid)['correct']
    att_res=client.post(f"/study/api/sessions/{session['id']}/attempts/{qid}",headers=guest_headers,json={
        'submission_id':'guest-sub-1',
        'answer':correct,
        'note':'guest test note',
        'confidence':'sure',
        'elapsed':5
    })
    assert att_res.status_code==200
    attempt=att_res.json()
    assert attempt['result']=='correct'

    # Check history and analytics for guest
    history=client.get('/study/api/history',headers=guest_headers).json()
    assert len(history)==1 and history[0]['id']==attempt['id']

    analytics=client.get('/study/api/analytics',headers=guest_headers).json()
    assert analytics['unique']==1 and analytics['correct']==1

    # Alternative endpoint alias
    r2=client.post('/study/api/login/guest')
    assert r2.status_code==200
    assert 'access_token' in r2.json()


def test_question_feedback_flow(client):
    s=start(client); qid=s['questions'][0]['id']
    # Unauthenticated
    assert client.post(f'/study/api/questions/{qid}/feedback',json={'content':'題幹有錯'}).status_code==401
    assert client.get(f'/study/api/questions/{qid}/feedback').status_code==401

    # Non-existent question
    assert client.post('/study/api/questions/not-exist-999/feedback',headers=auth(),json={'content':'題目不存在'}).status_code==404

    # Empty content
    assert client.post(f'/study/api/questions/{qid}/feedback',headers=auth(),json={'content':'   '}).status_code==422
    # Invalid category
    assert client.post(f'/study/api/questions/{qid}/feedback',headers=auth(),json={'content':'測試','category':'invalid_cat'}).status_code==422

    # Successful submission with session_id
    r=client.post(f'/study/api/questions/{qid}/feedback',headers=auth(),json={
        'content':'題目第二行公式符號有誤',
        'category':'question_error',
        'session_id':s['id']
    })
    assert r.status_code==200,r.text
    fb=r.json()
    assert fb['content']=='題目第二行公式符號有誤'
    assert fb['category']=='question_error'
    assert fb['session_id']==s['id']
    assert fb['status']=='open'

    # Retrieve feedback for this question
    r_list=client.get(f'/study/api/questions/{qid}/feedback',headers=auth())
    assert r_list.status_code==200
    feedbacks=r_list.json()
    assert len(feedbacks)==1 and feedbacks[0]['id']==fb['id']

    # User isolation: another user does not see this user's feedback
    r_other=client.get(f'/study/api/questions/{qid}/feedback',headers=auth('1002'))
    assert r_other.status_code==200
    assert len(r_other.json())==0

    # Guest user can also submit feedback
    guest_login=client.post('/study/api/guest-login').json()
    guest_auth={'Authorization':'Bearer '+guest_login['access_token']}
    g_res=client.post(f'/study/api/questions/{qid}/feedback',headers=guest_auth,json={
        'content':'訪客回饋：答案可能有多個',
        'category':'answer_error'
    })
    assert g_res.status_code==200
    g_fb=g_res.json()
    assert g_fb['content']=='訪客回饋：答案可能有多個'
    assert g_fb['user_id'].startswith('guest_')

    # Guest retrieval
    g_list=client.get(f'/study/api/questions/{qid}/feedback',headers=guest_auth).json()
    assert len(g_list)==1 and g_list[0]['id']==g_fb['id']


def test_semester_filter_separates_same_year_and_exam(client):
    catalog=client.get('/study/api/catalog',headers=auth()).json()
    assert next(s for s in catalog['subjects'] if s['name']=='物理')['semesters']==[1,2]
    groups=[]
    for semester in (1,2):
        rows=client.get(f'/study/api/questions?subject=物理&year=112&exam=1&semester={semester}',headers=auth()).json()
        assert rows and all(q['semester']==semester and q['exam']==1 and q['year']==112 for q in rows)
        session=start(client,subject='物理',year=112,exam=1,semester=semester)
        assert session['filters']['semester']==semester
        assert all(q['semester']==semester for q in session['questions'])
        groups.append({q['source_id'] for q in rows})
    assert not groups[0]&groups[1]
    assert client.post('/study/api/sessions',headers=auth(),json={'semester':3}).status_code==422
    assert client.get('/study/api/questions?semester=3',headers=auth()).status_code==422


def test_question_list_is_bounded_and_can_be_paged_without_answers(client):
    first=client.get('/study/api/questions?limit=17',headers=auth())
    second=client.get('/study/api/questions?limit=17&offset=17',headers=auth())
    assert len(first.json())==len(second.json())==17
    assert first.headers['x-next-offset']=='17' and second.headers['x-next-offset']=='34'
    assert not {q['id'] for q in first.json()}&{q['id'] for q in second.json()}
    assert int(first.headers['x-total-count'])>100
    assert len(client.get('/study/api/questions',headers=auth()).json())==100
    last=client.get('/study/api/questions?offset='+first.headers['x-total-count'],headers=auth())
    assert last.json()==[] and last.headers['x-next-offset']==''
    assert not any({'answer','correct','answer_images'} & q.keys() for q in first.json()+second.json())
    assert client.get('/study/api/questions?limit=201',headers=auth()).status_code==422
    assert client.get('/study/api/questions?offset=-1',headers=auth()).status_code==422


def test_public_review_status_tracks_content_without_leaking_answers(client):
    from scripts.question_quality import fingerprint
    module = client.app_module
    q = {'source_id': 'review-state', 'subject': '數學 A', 'body': '2 + 2 = ?', 'stem': '2 + 2 = ?',
         'kind': 'single', 'options': ['A', 'B'], 'correct': ['A'],
         'answer': '4', 'content_origin': 'original', 'images': [], 'answer_images': []}
    def exposed(value):
        return module.public(module.unpack({'id': 'test', 'version': 'v1', 'content': json.dumps(value)}))
    assert exposed(q)['review_status'] == 'pending'
    q['quality_review'] = {'status': 'verified', 'fingerprint': fingerprint(q)}
    result = exposed(q)
    assert result['review_status'] == 'verified'
    assert not {'answer', 'correct', 'quality_review', 'fingerprint'} & result.keys()
    q['answer'] = '5'
    assert exposed(q)['review_status'] == 'pending'


def test_reviewed_earth_paper_has_bound_context_figures_and_source_key(client):
    import re
    rows=client.get('/study/api/questions?subject=地科&year=114&semester=1&exam=3&limit=200',headers=auth()).json()
    paper={int(q['number']):q for q in rows if q['source_id'].startswith('earth-science-11413-')}
    assert set(paper)==set(range(1,51))-{5}
    assert all(q['review_status']=='verified' and q['grading']=='auto' for q in paper.values())
    for n,q in paper.items():
        assert not re.search(r'[。！？?]\s*[A-E]\s*$',q['body'])
        assert not {'answer','correct','quality_review','answer_images'}&q.keys()
        if n>=25:assert '百葉箱' not in (q.get('passage_text') or '')
    assert paper[14]['choices'][-1]['text']=='卷層雲。' # options continued on source page 2
    assert paper[47]['choices'][-1]['text']=='垂直對流旺盛的雲。' # source page 4
    assert '承接第49題' in paper[50]['passage_text'] and 'a1' in paper[50]['passage_text']
    assert sum(bool(q['images']) for q in paper.values())==41
    s=start(client,subject='地科',year=114,semester=1,exam=3,concept='衛星雲圖判讀',count=10)
    assert len(s['questions'])==6
    q=next(q for q in s['questions'] if int(q['number'])==50)
    attempt=submit(client,s,q,['C']).json()
    assert attempt['method']=='auto' and attempt['result']=='correct'
    assert attempt['reference'].startswith('原卷標示答案：C')


def test_adaptation_provenance_cannot_publish_an_editorial_answer(client):
    q={'content_origin':'adapted','subject':'物理','year':114,'number':'9',
       'source_summary':'正確答案是 B；推導得到 5.0625，請選 B。','answer':'B','correct':['B'],'explanation':'private derivation'}
    result=client.app_module.public(q)
    assert '原題 9' in result['source_summary']
    assert 'B' not in result['source_summary'] and '5.0625' not in result['source_summary']
    assert not {'answer','correct','explanation'}&result.keys()


def test_reviewed_astronomy_paper_keeps_disputed_originals_and_uses_labelled_replacements(client):
    rows=client.get('/study/api/questions?subject=地科&year=114&semester=1&exam=2&limit=200',headers=auth()).json()
    paper={int(q['number']):q for q in rows if q['source_id'].startswith('earth-science-11412-')}
    assert set(paper)==set(range(1,51))
    for n in (3,4,8,47,48):
        q=paper[n];assert q['content_origin']=='adapted' and q['source_id'].endswith('-adapted')
        assert '原題' in q['source_summary'] and '原卷標示' not in q['source_summary']
        original=q['source_id'].removesuffix('-adapted')
        with client.app_module.db() as c:
            assert c.execute('select status from question_versions where source_id=? and active=1',(original,)).fetchone()['status']=='disputed'
    assert all(q['review_status']=='verified' for q in paper.values())
    assert len(paper[20]['images'])==3 and paper[20]['choices'][2]['text']=='圖 C'
    assert len(paper[50]['choices'])==3
    assert '0.02' in paper[32]['passage_text'] # source paragraph continues on page 3
    assert '星座盤' not in paper[45]['passage_text']
    q=paper[3];s=start(client,subject='地科',year=114,semester=1,exam=2,concept=q['concept'],count=20)
    selected=next(x for x in s['questions'] if x['source_id']==q['source_id'])
    result=submit(client,s,selected,['A']).json()
    assert result['result']=='correct' and result['reference'].startswith('改編參考答案：A')
    assert '1.76' in result['explanation']


def test_pwa_assets_and_service_worker(client):
    r_manifest = client.get('/study/manifest.webmanifest')
    assert r_manifest.status_code == 200
    manifest = r_manifest.json()
    assert manifest['display'] == 'standalone'
    assert manifest['start_url'] == '/study/'
    assert len(manifest['icons']) >= 2

    r_sw = client.get('/study/sw.js')
    assert r_sw.status_code == 200
    assert r_sw.headers.get('Service-Worker-Allowed') == '/study/'
    assert 'study-cache-v1' in r_sw.text

    r_icon = client.get('/study/icons/icon-192.png')
    assert r_icon.status_code == 200
    assert r_icon.headers.get('content-type') == 'image/png'

    r_apk = client.get('/study/api/app-download')
    assert r_apk.status_code == 200
    assert r_apk.headers.get('content-disposition') == 'attachment; filename="Study.apk"'
    assert r_apk.headers.get('content-type') == 'application/vnd.android.package-archive'

    r_qr = client.get('/study/qr-download.svg')
    assert r_qr.status_code == 200

