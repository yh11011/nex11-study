"""Synthetic source documents only; never execute downloaded question-bank code."""
import json
import sqlite3
from pathlib import Path
import fitz
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_api import auth,client
from scripts.extract_all_gsat import parse_answer_tables,store,record,parse_standard_exam
from scripts.build_exam_materials import markdown_record
from library import install


def test_merged_math_subblanks_are_values_not_identifiers():
    rows=[['題號','答案','題號',None,'答案','題號','答案'],
          ['1','2','13','13-1','9','18','3'],
          ['2','1',None,'13-2','1','19','／'],
          ['3','1',None,'13-3','0','20','／']]
    assert parse_answer_tables([rows]).cells=={'13':{1:'9',2:'1',3:'0'}}
    assert parse_answer_tables([rows])=={'1':'2','2':'1','3':'1','13':'910','18':'3','19':'／','20':'／'}
    with pytest.raises(ValueError,match='Missing subblank'):
        parse_answer_tables([[['題號','答案'],['13-1','9'],['13-3','0']]])
    with pytest.raises(ValueError,match='Conflicting'):
        parse_answer_tables([[['題號','答案'],['1','A'],['1','B']]])


def test_absent_nonchoice_answer_fails_instead_of_a_placeholder(monkeypatch,tmp_path):
    import scripts.extract_all_gsat as m
    monkeypatch.setattr(m,'clean_pdf_pages',lambda p:['第壹部分、\n1. Describe the experiment.'])
    monkeypatch.setattr(m,'parse_choice_answers',lambda p:{'1':'／'})
    monkeypatch.setattr(m,'parse_nonchoice',lambda p:{})
    with pytest.raises(ValueError,match='missing reference answer'):
        parse_standard_exam(115,'自然',tmp_path)


def test_publish_is_inactive_transactional_and_preserves_created_at(tmp_path):
    path=tmp_path/'bank.db'
    q=record(115,'英文',1,'A real question','B')
    store([q],path)
    with sqlite3.connect(path) as c:
        original=c.execute('select created_at from gsat_questions').fetchone()[0]
        c.execute("update gsat_questions set active=1")
    q2=record(115,'英文',2,'Another real question','A')
    with pytest.raises(ValueError,match='active practice'):
        store([q2,q],path)
    with sqlite3.connect(path) as c:
        assert c.execute('select count(*) from gsat_questions').fetchone()[0]==1
        c.execute('update gsat_questions set active=0')
    q['answer']='C';store([q],path)
    with sqlite3.connect(path) as c:
        row=c.execute('select active,status,answer,created_at from gsat_questions').fetchone()
        assert row==(0,'pending_review','C',original)


def test_markdown_answer_placeholder_is_not_accepted(tmp_path):
    path=tmp_path/'單選題_第01題.md'
    path.write_text('''- **題號**：第1題
- **正確答案**：`原試卷未附簡答`

## 題目內容

Which statement best explains the observed result? (A) One (B) Two

---
''')
    q=markdown_record(path,tmp_path,['Which statement best explains the observed result?'])
    assert not q['answer']
    assert q['content_status']=='source_reference'
    assert q['flags'] and q['page_hint']==1


@pytest.fixture
def paper_client(client,tmp_path):
    root=tmp_path/'papers';private=root/'data/private';private.mkdir(parents=True)
    doc=fitz.open()
    for text in ['Question page','Reference answer page']:
        page=doc.new_page();page.insert_text((50,70),text)
    doc.save(private/'paper.pdf');doc.close()
    qs=[{'id':'q1','number':'1','stem':'Synthetic question','answer':'SECRET ANSWER',
         'explanation':'SECRET EXPLANATION','content_status':'source_reference','flags':[]}]
    (private/'index.json').write_text(json.dumps(qs))
    item={'id':'public-paper','track':'gsat','visibility':'public','owner_user_id':'1',
          'question_index':'index.json','assets':[{'name':'Questions','path':'paper.pdf','pages':2,'visibility':'public'},
                                                 {'name':'Answers','path':'paper.pdf','pages':2,'visibility':'owner'}]}
    (private/'gsat.json').write_text(json.dumps([item]))
    term={**item,'id':'private-paper','track':'term','visibility':'owner'}
    (private/'term.json').write_text(json.dumps([term]))
    app=FastAPI();install(app,client.app_module.db,client.app_module.user,root)
    with TestClient(app) as c:yield c


def test_paper_pages_enforce_item_and_asset_permissions(paper_client):
    c=paper_client
    prefix='/study/api/library/'
    assert c.get(prefix+'public-paper/files/0/pages/1').status_code==401
    r=c.get(prefix+'public-paper/files/0/pages/1',headers=auth('2'))
    assert r.status_code==200 and r.content.startswith(b'\x89PNG')
    assert r.headers['cache-control']=='no-store'
    for route in ['public-paper/files/0/pages/0','public-paper/files/0/pages/3',
                  'public-paper/files/1/pages/1','private-paper/files/0/pages/1']:
        assert c.get(prefix+route,headers=auth('2')).status_code==404
    assert c.get(prefix+'private-paper/files/0/pages/2',headers=auth('1')).status_code==200
    assert c.get('/study/api/library?track=term',headers=auth('2')).json()==[]


def test_question_indexes_never_leak_answers_or_private_paths(paper_client):
    c=paper_client;prefix='/study/api/library/'
    r=c.get(prefix+'public-paper/questions',headers=auth('2'))
    assert r.status_code==200
    assert 'SECRET' not in r.text and 'answer' not in r.json()[0]
    assert c.get(prefix+'public-paper/questions/q1/answer',headers=auth('2')).status_code==404
    answer=c.get(prefix+'public-paper/questions/q1/answer',headers=auth('1')).json()
    assert answer['answer']=='SECRET ANSWER'
    listing=c.get('/study/api/library?track=gsat',headers=auth('2')).json()
    assert 'question_index' not in listing[0] and 'owner_user_id' not in listing[0]
    assert not listing[0]['can_read_answers']
    assert c.get(prefix+'private-paper/questions',headers=auth('2')).status_code==404


def test_answer_repair_does_not_enable_questions_or_change_grading():
    import copy
    from scripts.apply_answer_evidence import apply_answers
    from scripts.question_quality import fingerprint
    q={'source_id':'legacy','source_sha256':'sha','body':'Original prompt',
       'answer':'unknown','grading':'record','status':'disputed'}
    repaired=copy.deepcopy(q);repaired['answer']='B'
    fix={'answer':'B','source_sha256':'sha','question_fingerprint':fingerprint(q),
         'result_fingerprint':fingerprint(repaired),'pages':[2],'basis':'Source key checked'}
    cat,report=apply_answers({'questions':[q]},{'legacy':fix})
    assert report['changed']==1
    assert cat['questions'][0]['status']=='disputed' and cat['questions'][0]['grading']=='record'
    assert apply_answers(cat,{'legacy':fix})[1]['changed']==0
    changed=copy.deepcopy(q);changed['body']='Different prompt'
    with pytest.raises(ValueError,match='prompt changed'):
        apply_answers({'questions':[changed]},{'legacy':fix})
    with pytest.raises(ValueError,match='source changed'):
        apply_answers({'questions':[{**q,'source_sha256':'other'}]},{'legacy':fix})


def test_paper_search_matches_prompts_without_leaking_answer_or_private_index(paper_client):
    c=paper_client
    rows=c.get('/study/api/library?track=gsat&q=Synthetic',headers=auth('2')).json()
    assert [r['id'] for r in rows]==['public-paper']
    assert c.get('/study/api/library?track=gsat&q=SECRET',headers=auth('2')).json()==[]
    assert c.get('/study/api/library?track=term&q=Synthetic',headers=auth('2')).json()==[]
    assert len(c.get('/study/api/library?track=term&q=Synthetic',headers=auth('1')).json())==1
    assert c.get('/study/api/library?track=gsat&q='+('a'*201),headers=auth('2')).status_code==422
