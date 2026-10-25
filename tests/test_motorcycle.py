import json
import uuid

import pytest
from test_api import client, auth, private
from motorcycle import balanced
from scripts.catalog_store import import_catalog_into
from scripts.import_motorcycle import merge
from scripts.question_quality import fingerprint


@pytest.fixture
def moto(client):
    # Authored, isolated fixtures: no official questions or production writes.
    bank=[]
    for i in range(240):
        q={'source_id':f'moto-test-{i}', 'subject':'機車筆試', 'year':115, 'number':str(i),
           'kind':'single','question_type':'單選題','grading':'auto','status':'ready',
           'stem':f'測試情境第 {i} 題，應選擇哪個作法？', 'body':f'測試情境第 {i} 題，應選擇哪個作法？(1)測試甲(2)測試乙(3)測試丙',
           'options':['1','2','3'],'correct':['1'],'answer':'(1)測試甲',
           'option_a':'測試甲','option_b':'測試乙','option_c':'測試丙',
           'concept':f'觀念{i%12}', 'motorcycle_topic':f'主題{i%4}', 'motorcycle_family':f'family-{i}',
           'images':[],'source':'隔離測試','content_origin':'authored','explanation':'測試用觀念解說'}
        q['quality_review']={'status':'verified','fingerprint':fingerprint(q)};bank.append(q)
    with client.app_module.db() as c:import_catalog_into(c,{'questions':bank,'require_quality_review':True})
    return client


def create(c, stage='diagnostic', source=None, uid='1001'):
    return c.post('/study/api/motorcycle/sessions',headers=auth(uid),json={'stage':stage,'source_diagnostic':source})


def paper(c,sid):return c.get('/study/api/sessions/'+sid,headers=auth()).json()
def progress(c):return c.get('/study/api/motorcycle/progress',headers=auth()).json()['sessions']

def finish(c,s,wrong=0,unsure=0,only=None):
    answers={q['id']:{'answer':['2' if i<wrong else '1'],'confidence':'guess' if i<unsure else 'sure'}
             for i,q in enumerate(s['questions'][:only])}
    r=c.post('/study/api/sessions/'+s['id']+'/submit',headers=auth(),json={'submission_id':str(uuid.uuid4()),'answers':answers})
    assert r.status_code==200,r.text


def test_two_papers_idempotency_and_isolation(moto):
    r=create(moto);assert r.status_code==200,r.text
    sid=r.json()['id'];s=paper(moto,sid)
    assert len(s['questions'])==50
    assert create(moto).json()['id']==sid
    assert create(moto,'adaptive',sid).status_code==409
    assert create(moto,'adaptive',sid,uid='1002').status_code==404
    q=s['questions'][0]
    assert not {'answer','correct','explanation'} & q.keys()
    assert moto.post(f'/study/api/sessions/{sid}/attempts/{q["id"]}',headers=auth(),json={'submission_id':str(uuid.uuid4()),'answer':['1']}).status_code==409
    finish(moto,s,wrong=12,unsure=4)
    p=progress(moto)[0];assert p['score']==76 and p['uncertain']==4 and p['weaknesses']
    r=create(moto,'adaptive',sid);assert r.status_code==200,r.text
    second=paper(moto,r.json()['id'])
    assert create(moto,'adaptive',sid).json()['id']==second['id']
    assert not {q['source_id'] for q in s['questions']} & {q['source_id'] for q in second['questions']}
    finish(moto,second)
    result=progress(moto)[1]
    assert result['target_count']==30 and result['general_count']==20 and result['reached']
    assert moto.get('/study/api/motorcycle/progress',headers=auth('1002')).json()['sessions']==[]


def test_high_score_full_verification_and_guessing(moto):
    first=paper(moto,create(moto).json()['id']);finish(moto,first,unsure=6)
    second=paper(moto,create(moto,'adaptive',first['id']).json()['id'])
    assert second['filters']['verification'] is False
    finish(moto,second,unsure=6)
    assert progress(moto)[1]['reached'] is False


def test_all_correct_and_optional_reinforcement(moto):
    first=paper(moto,create(moto).json()['id']);finish(moto,first)
    second=paper(moto,create(moto,'adaptive',first['id']).json()['id'])
    assert second['filters']['verification'] is True
    assert create(moto,'reinforcement',first['id']).status_code==409
    finish(moto,second,wrong=1)
    assert progress(moto)[1]['reached'] is True
    third=paper(moto,create(moto,'reinforcement',first['id']).json()['id'])
    assert len(third['questions'])==10
    assert create(moto,'reinforcement',first['id']).json()['id']==third['id']
    assert not {q['id'] for q in third['questions']} & {q['id'] for q in first['questions']+second['questions']}


def test_unanswered_are_gaps_not_inflated_score(moto):
    first=paper(moto,create(moto).json()['id']);finish(moto,first,only=1)
    p=progress(moto)[0];assert p['score']==2
    assert sum(w['wrong'] for w in p['weaknesses'])==49
    assert len([i for w in p['weaknesses'] for i in w['items'] if i['unanswered']])==49


def test_insufficient_bank_rolls_back(moto):
    with moto.app_module.db() as c:c.execute('UPDATE question_versions SET active=0')
    assert create(moto).status_code==422
    assert progress(moto)==[]


def test_balanced_and_unique_families():
    pool=[{'id':str(i),'source_id':str(i),'concept':f'c{i%10}','motorcycle_topic':f't{i%5}','motorcycle_family':f'f{i//2}'} for i in range(200)]
    qs=balanced(pool,50,'test',unique_families=True)
    assert len(qs)==len({q['motorcycle_family'] for q in qs})==50
    from collections import Counter
    assert set(Counter(q['motorcycle_topic'] for q in qs).values())=={10}
    assert qs==balanced(pool,50,'test',unique_families=True)


def test_merge_keeps_existing_and_rejects_lost_ids():
    normal={'source_id':'old','subject':'數學 A'}
    q={'source_id':'moto','subject':'機車筆試'}
    old={'questions':[normal,q]}
    assert merge(old,{'questions':[q]})['questions']==[normal,q]
    with pytest.raises(ValueError):merge(old,{'questions':[]})


def test_rebuild_carries_bank_and_checks_figure_integrity(tmp_path):
    from scripts.import_motorcycle import preserve_for_rebuild
    from pathlib import Path
    import hashlib
    root=tmp_path/'live';stage=tmp_path/'stage'
    (root/'data/rendered').mkdir(parents=True)
    content=b'isolated-source-crop';name='motorcycle-test.png'
    (root/'data/rendered'/name).write_bytes(content)
    q={'source_id':'moto','subject':'機車筆試','source_sha256':'a'*64,'images':[name],
       'visual_materials':[{'file':name,'sha256':hashlib.sha256(content).hexdigest(),'source_sha256':'a'*64,
                            'verification':'source_crop','regions':[{'page':1,'bbox':[101,20,200,80]}]}]}
    (root/'data/catalog.json').write_text(json.dumps({'questions':[q]}))
    preserve_for_rebuild(root,stage)
    assert json.loads((stage/'data/private/motorcycle-preserved.json').read_text())['questions']==[q]
    assert (stage/'data/rendered'/name).read_bytes()==content
    (root/'data/rendered'/name).write_bytes(b'changed')
    with pytest.raises(ValueError):preserve_for_rebuild(root,tmp_path/'bad-stage')


def test_single_weakness_and_short_target_pool(moto):
    first=paper(moto,create(moto).json()['id'])
    concept=first['questions'][0]['concept']
    answers={q['id']:{'answer':['2' if q['concept']==concept else '1'],'confidence':'sure'} for q in first['questions']}
    # One weak concept must not be discarded just because fewer than five were seen.
    moto.post('/study/api/sessions/'+first['id']+'/submit',headers=auth(),json={'submission_id':str(uuid.uuid4()),'answers':answers})
    # Force an otherwise passing diagnostic below the verification threshold through guessed answers.
    with moto.app_module.db() as c:
        c.execute("UPDATE attempts SET confidence='guess' WHERE session_id=? AND question_id IN (SELECT question_id FROM attempts WHERE session_id=? LIMIT 6)",(first['id'],first['id']))
    second=paper(moto,create(moto,'adaptive',first['id']).json()['id'])
    assert len(second['questions'])==50
    assert len(second['filters']['targeted_ids'])>0
    assert any(q['concept']==concept for q in second['questions'] if q['id'] in second['filters']['targeted_ids'])


def test_publication_validates_scope_and_preserves_records(moto,tmp_path,monkeypatch):
    from scripts.publish_motorcycle import publish,validate_change
    import contextlib
    from pathlib import Path
    root=tmp_path/'publish';(root/'data/private').mkdir(parents=True)
    with moto.app_module.db() as c:
        qs=[json.loads(r['content']) for r in c.execute('SELECT content FROM question_versions WHERE active=1')]
    normal={'source_id':'other','subject':'數學 A'}
    with pytest.raises(ValueError):validate_change({'questions':[normal]}, {'questions':qs})
    first=paper(moto,create(moto).json()['id']);finish(moto,first,only=1)
    # Publish against an isolated database; the real systemd service is never touched.
    import sqlite3
    with sqlite3.connect(moto.app_module.DB_PATH) as src,sqlite3.connect(root/'data/study.db') as dst:src.backup(dst)
    baseline={'questions':qs,'require_quality_review':True}
    (root/'data/catalog.json').write_text(json.dumps(baseline))
    candidate=root/'candidate.json';candidate.write_text(json.dumps(baseline))
    monkeypatch.setattr('scripts.publish_motorcycle.stopped_service',lambda _:contextlib.nullcontext())
    result=publish(candidate,root)
    assert result['motorcycle_questions']==240
    with sqlite3.connect(root/'data/study.db') as c:
        assert c.execute('SELECT count(*) FROM attempts').fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM sessions').fetchone()[0]==1
    assert not (root/'data/private/term-publication-journal.json').exists()
