import contextlib
import copy
import json
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from apcs import digest, import_bank, init_schema, install, problem_level
from apcs_worker import evaluate, process_one


def fixture_bank():
    base={'owner_user_id':'1','visibility':'private','exam':'test','number':1,'topic':'測試',
          'sources':[{'url':'https://example.org/authored-fixture','sha256':'a'*64}], 'assets':[], 'content_status':'fixture'}
    return {'problems':[
      {**base,'id':'fixture-concept','kind':'concept','title':'測試觀念題','body':'2+3 等於多少？','options':['4','5'],'correct':'5','solution':'相加得到 5。','judge_ready':True,'judge_label':'題本答案判分'},
      {**base,'id':'fixture-code','kind':'coding','title':'測試加法','body':'讀入兩個整數，輸出總和。','samples':[{'input':'2 3\n','output':'5\n'}],
       'tests':[{'input':'-2 2\n','output':'0\n'}], 'solution':'參考解答','judge_ready':True,'judge_label':'Study 自建評測',
       'test_review':{'independent_comparisons':10}}], 'inventory':{'concept':1,'coding':1}}


@pytest.fixture
def api(tmp_path,monkeypatch):
    path=tmp_path/'study.db';private=tmp_path/'private';private.mkdir()
    monkeypatch.setenv('STUDY_LIBRARY_DIR',str(private))
    @contextlib.contextmanager
    def db():
        c=sqlite3.connect(path,timeout=5);c.row_factory=sqlite3.Row
        try:yield c;c.commit()
        except BaseException:c.rollback();raise
        finally:c.close()
    def user(authorization:str=Header(default='')):
        if authorization not in ('1','2'):raise HTTPException(401)
        return authorization
    app=FastAPI();install(app,db,user,tmp_path)
    bank=fixture_bank()
    with db() as c:
        import_bank(c,bank,private)
        c.execute("INSERT INTO apcs_meta VALUES('worker',?)",(json.dumps({'time':time.time()}),))
    with TestClient(app) as client:
        client.db=db;client.private=private;client.db_path=path;client.bank=bank
        yield client


def detail(api,pid='fixture-code'):
    return api.get('/study/api/apcs/problems/'+pid,headers={'Authorization':'1'}).json()


def submit(api,mode='judge',pid='fixture-code',rid='request-001',code='print(5)',**extra):
    p=detail(api,pid)
    body={'request_id':rid,'version':p['version'],'mode':mode,'code':code,**extra}
    return api.post('/study/api/apcs/problems/'+pid+'/submissions',headers={'Authorization':'1'},json=body)


def test_access_no_hidden_data_and_assets(api):
    assert api.get('/study/api/apcs/problems').status_code==401
    assert api.get('/study/api/apcs/problems',headers={'Authorization':'2'}).json()['problems']==[]
    p=detail(api);assert not {'tests','test_review','reference_code','solution','owner_user_id'}&p.keys()
    assert 'correct' not in detail(api,'fixture-concept')
    for suffix in ('','/solution','/assets/0'):
        assert api.get('/study/api/apcs/problems/fixture-code'+suffix,headers={'Authorization':'2'}).status_code==404
    assert api.get('/study/api/apcs/problems/fixture-code/assets/-1',headers={'Authorization':'1'}).status_code==404


def test_queue_idempotency_limits_and_ownership(api):
    first=submit(api);assert first.status_code==200,first.text
    assert submit(api).json()['id']==first.json()['id']
    assert submit(api,code='print(6)').status_code==409
    assert submit(api,rid='request-002').status_code==200
    assert submit(api,rid='request-003').status_code==429
    assert api.get('/study/api/apcs/submissions/'+first.json()['id'],headers={'Authorization':'2'}).status_code==404


def test_draft_conflict_and_isolation(api):
    url='/study/api/apcs/problems/fixture-code/draft';body={'code':'print(5)','revision':0}
    assert api.put(url,headers={'Authorization':'1'},json=body).json()['revision']==1
    assert api.put(url,headers={'Authorization':'1'},json=body).status_code==409
    assert detail(api)['draft']['code']=='print(5)'
    assert api.put(url,headers={'Authorization':'2'},json=body).status_code==404


def test_concept_grading_and_history_preserved(api):
    p=detail(api,'fixture-concept');r=submit(api,'concept','fixture-concept',answer='5',code='');assert r.json()['result']['verdict']=='AC'
    bank=copy.deepcopy(api.bank);bank['problems'][0]['body']='題目新版'
    with api.db() as c:import_bank(c,bank,api.private)
    assert detail(api,'fixture-concept')['history'][0]['id']==r.json()['id']
    assert api.post('/study/api/apcs/problems/fixture-concept/submissions',headers={'Authorization':'1'},json={'request_id':'request-old','version':p['version'],'mode':'concept','answer':'5'}).status_code==409
    with api.db() as c:
        import_bank(c,bank,api.private);assert c.execute('SELECT count(*) FROM apcs_versions').fetchone()[0]==3


def test_worker_and_sample_does_not_complete(api):
    class FakeRunner:
        image='sha256:'+'b'*64
        def run(self,code,stdin,*args,**kwargs):return {'verdict':'OK','stdout':str(sum(map(int,stdin.split()))),'stderr':'','seconds':.01}
    r=submit(api,mode='sample').json();assert process_one(api.db_path,FakeRunner())
    result=api.get('/study/api/apcs/submissions/'+r['id'],headers={'Authorization':'1'}).json()
    assert result['result']['verdict']=='AC' and result['runtime']==FakeRunner.image
    items=api.get('/study/api/apcs/problems',headers={'Authorization':'1'}).json()['problems']
    assert next(p for p in items if p['id']=='fixture-code')['progress']['solved']==0
    submit(api,rid='request-judge');process_one(api.db_path,FakeRunner())
    items=api.get('/study/api/apcs/problems',headers={'Authorization':'1'}).json()['problems']
    assert next(p for p in items if p['id']=='fixture-code')['progress']['solved']==1


def test_judge_failures_hide_private_test_output():
    class FakeRunner:
        def run(self,*args,**kw):return {'verdict':'OK','stdout':'WRONG','stderr':'private test data','seconds':.01}
    result=evaluate(FakeRunner(),fixture_bank()['problems'][1],'anything','judge')
    assert result['verdict']=='WA' and result['samples']==[] and 'private' not in json.dumps(result)
    class Broken:
        def run(self,*args,**kw):return {'verdict':'IE','stdout':'','stderr':'','seconds':0}
    assert evaluate(Broken(),fixture_bank()['problems'][1],'anything','judge')['verdict']=='IE'


def test_unready_and_worker_unavailable(api):
    bank=copy.deepcopy(api.bank);bank['problems'][1]['judge_ready']=False
    with api.db() as c:import_bank(c,bank,api.private)
    assert submit(api).status_code==409
    assert submit(api,mode='sample').status_code==200
    with api.db() as c:c.execute("DELETE FROM apcs_meta WHERE key='worker'")
    assert submit(api,mode='sample',rid='request-other').status_code==503


def test_bank_invalid_transaction_rolls_back(api):
    bank=copy.deepcopy(api.bank);bank['problems'][1]['tests']=[]
    with pytest.raises(ValueError):
        with api.db() as c:import_bank(c,bank,api.private)
    assert len(api.get('/study/api/apcs/problems',headers={'Authorization':'1'}).json()['problems'])==2


def test_authored_refresh_preserves_other_apcs(tmp_path,monkeypatch):
    import scripts.add_apcs as authored
    path=tmp_path/'catalog.json';p={'source_id':'apcs-historical-1','subject':'APCS'}
    path.write_text(json.dumps({'questions':[p], 'papers':[]}));monkeypatch.setattr(authored,'CATALOG',path)
    authored.main();first=path.read_bytes();authored.main();assert path.read_bytes()==first
    assert p in json.loads(first)['questions']


def test_problem_level_classification(api):
    items=api.get('/study/api/apcs/problems',headers={'Authorization':'1'}).json()['problems']
    levels={p['id']:p['level'] for p in items}
    assert levels=={'fixture-concept':'觀念','fixture-code':'初級'}
    assert problem_level({'kind':'concept','title':'任一觀念'})=='觀念'
    assert problem_level({'kind':'coding','title':'成績指標 (APCS 2016-03 中級)','exam':'2016-03','number':1})=='中級'
    assert problem_level({'kind':'coding','title':'線段覆蓋長度 (APCS 2016-03 中高級)','exam':'2016-03','number':3})=='中高級'
    assert problem_level({'kind':'coding','title':'血緣關係 (APCS 2016-03 高級)','exam':'2016-03','number':4})=='高級'
    assert problem_level({'kind':'coding','title':'1. 分糖果','exam':'2026-01-b','number':1})=='初級'
    assert problem_level({'kind':'coding','title':'1. 彗星撞擊','exam':'2025-10-m','number':1})=='中級'
    assert problem_level({'kind':'coding','title':'1. 比例分割','exam':'2026-03-mh','number':1})=='中高級'
    assert problem_level({'kind':'coding','title':'1. 步道規劃','exam':'2026-03-h','number':1})=='高級'
