"""Exercise staged writes and failures across the metadata/SQLite boundary."""
import copy
import json
import sqlite3
from contextlib import nullcontext

import pytest

from test_api import client
from scripts import rebuild_questions as rebuild
from scripts.catalog_store import import_catalog_into
from scripts.file_publication import recover_publication
from scripts.material_inventory import inventory

def refresh_inventory(stage,catalog):
    (stage/"data/private/material-inventory.json").write_text(json.dumps(inventory(catalog,[],stage/"data/rendered")))


@pytest.fixture
def prepared(client,tmp_path,monkeypatch):
    root=tmp_path/'site';(root/'scripts').mkdir(parents=True)
    (root/'scripts/build_question_candidate.sh').write_text('exit 0\n')
    private=root/'data/private';private.mkdir(parents=True)
    (root/'data/rendered').mkdir()
    (private/'term.json').write_text('[]');(private/'exam-materials-report.json').write_text('{}')
    source=tmp_path/'source';(source/'高二歷屆md版').mkdir(parents=True)
    (source/'高二歷屆md版/sample.md').write_text('immutable source')
    db=root/'data/study.db'
    with sqlite3.connect(client.app_module.DB_PATH) as original,sqlite3.connect(db) as c:original.backup(c)
    with sqlite3.connect(db) as c:
        q=json.loads(c.execute("select content from question_versions where active=1 and status='ready' and source_id like 'apcs-%' limit 1").fetchone()[0])
        q.pop('quality_review',None)
        catalog={'questions':[q]};import_catalog_into(c,catalog)
        c.execute('create table user_work (id text primary key, note text)')
        c.execute("insert into user_work values('user','latest unsaved source-independent work')")
    (root/'data/catalog.json').write_text(json.dumps(catalog))
    stage=tmp_path/'candidate';rebuild.prepare(root,source,stage)
    new=copy.deepcopy(catalog);new['questions'][0]['body']+='\n補充題意。'
    (stage/'data/catalog.json').write_text(json.dumps(new))
    (stage/'data/rendered').mkdir();(stage/'data/rendered/immutable.png').write_bytes(b'image-fixture')
    with sqlite3.connect(db) as original,sqlite3.connect(stage/'data/study.db') as c:
        original.backup(c);import_catalog_into(c,new)
    report=rebuild.audit_db(stage/'data/study.db')
    (stage/'data/QUESTION_DB_AUDIT.json').write_text(json.dumps(report))
    (stage/'data/private/term-import-coverage.json').write_text('{"passed":true}')
    refresh_inventory(stage,new)
    rebuild.seal(root,source,stage)
    monkeypatch.setattr(rebuild,'stopped_service',lambda root:nullcontext())
    return root,source,stage,db,catalog


def assert_user_data(db):
    with sqlite3.connect(db) as c:
        assert c.execute('select * from user_work').fetchall()==[('user','latest unsaved source-independent work')]


def test_publish_retains_latest_user_work_and_old_versions(prepared):
    root,source,stage,db,old=prepared
    with sqlite3.connect(db) as c:prior=c.execute('select id,content from question_versions').fetchall()
    result=rebuild.publish(root,stage,db)
    assert result['published']
    with sqlite3.connect(db) as c:
        for qid,content in prior:assert c.execute('select content from question_versions where id=?',(qid,)).fetchone()==(content,)
        assert '補充題意' in c.execute('select content from question_versions where active=1').fetchone()[0]
    assert not (root/'data/private/term-publication-journal.json').exists()
    assert_user_data(db)


@pytest.mark.parametrize('change',['candidate','metadata','source','image','report'])
def test_stale_or_tampered_candidate_cannot_publish(prepared,change):
    root,source,stage,db,old=prepared
    original=(root/'data/catalog.json').read_bytes()
    if change=='candidate':(stage/'data/catalog.json').write_text('{}')
    elif change=='metadata':(root/'data/private/term.json').write_text('[ ]')
    elif change=='source':(source/'高二歷屆md版/sample.md').write_text('changed source')
    elif change=='report':(stage/'data/private/material-inventory.json').write_text('{}')
    else:(root/'data/rendered/immutable.png').write_bytes(b'different historical image')
    with pytest.raises(ValueError):rebuild.publish(root,stage,db)
    assert (root/'data/catalog.json').read_bytes()==original
    assert_user_data(db)


def test_error_after_database_commit_reconciles_previous_catalog(prepared,monkeypatch):
    root,source,stage,db,old=prepared
    publication=rebuild.publish_files
    def fail(updates,journal,finalize,**kwargs):
        def commit_then_fail():
            finalize();raise OSError('interrupted after DB commit')
        publication(updates,journal,finalize=commit_then_fail,**kwargs)
    monkeypatch.setattr(rebuild,'publish_files',fail)
    with pytest.raises(OSError):rebuild.publish(root,stage,db)
    assert json.loads((root/'data/catalog.json').read_text())==old
    with sqlite3.connect(db) as c:
        content=json.loads(c.execute('select content from question_versions where active=1').fetchone()[0])
        assert content['body']==old['questions'][0]['body']
    assert_user_data(db)


def test_process_interruption_retains_journal_for_startup_recovery(prepared,monkeypatch):
    root,source,stage,db,old=prepared
    publication=rebuild.publish_files
    def interrupt(updates,journal,finalize,**kwargs):
        def commit_then_interrupt():
            finalize();raise KeyboardInterrupt()
        publication(updates,journal,finalize=commit_then_interrupt,**kwargs)
    monkeypatch.setattr(rebuild,'publish_files',interrupt)
    with pytest.raises(KeyboardInterrupt):rebuild.publish(root,stage,db)
    journal=root/'data/private/term-publication-journal.json'
    assert journal.is_file()
    assert recover_publication(journal)
    # The API performs this same version import after its startup recovery.
    with sqlite3.connect(db) as c:
        import_catalog_into(c,json.loads((root/'data/catalog.json').read_text()))
        content=json.loads(c.execute('select content from question_versions where active=1').fetchone()[0])
        assert content['body']==old['questions'][0]['body']
    assert_user_data(db)


def test_duplicate_sources_abort_without_changing_active_questions(prepared):
    root,source,stage,db,old=prepared
    with sqlite3.connect(db) as c:
        before=c.execute('select id,active from question_versions').fetchall()
        with pytest.raises(ValueError,match='Duplicate source IDs'):
            import_catalog_into(c,{'questions':old['questions']*2})
        assert c.execute('select id,active from question_versions').fetchall()==before


def test_raw_pipeline_refuses_live_working_copy(tmp_path):
    import subprocess
    script=rebuild.ROOT/'scripts/build_question_candidate.sh'
    result=subprocess.run(['bash',str(script),'/no-source','/no-python'],cwd=tmp_path,capture_output=True,text=True)
    assert result.returncode==2
    assert 'isolated candidate' in result.stderr
    assert not (tmp_path/'data').exists()


def test_candidate_review_override_is_private_until_validated_publication(prepared,tmp_path):
    root,source,stage,db,old=prepared
    ledger=tmp_path/'candidate-reviews.json';ledger.write_text('{"complete_private_ledger":true}')
    fresh=tmp_path/'fresh-candidate'
    before=rebuild.file_snapshot(root)
    rebuild.prepare(root,source,fresh,reviews=ledger)
    assert (fresh/'data/private/question-reviews.json').read_bytes()==ledger.read_bytes()
    assert rebuild.file_snapshot(root)==before
    assert not (root/'data/private/question-reviews.json').exists()


def test_ready_original_can_be_replaced_only_by_a_verified_source_bound_adaptation(prepared):
    from scripts.question_quality import fingerprint
    import copy
    root,source,stage,db,old=prepared
    original=copy.deepcopy(old['questions'][0]);original.update(status='disputed',issue='已建立純文字改編版本；原版保留供歷史紀錄查閱')
    adaptation=copy.deepcopy(old['questions'][0]);adaptation.update(source_id=original['source_id']+'-adapted',
        original_source_id=original['source_id'],content_origin='adapted',source_summary='Corrected source ambiguity')
    adaptation['quality_review']={'status':'verified','fingerprint':fingerprint(adaptation)}
    candidate={'questions':[original,adaptation]};(stage/'data/catalog.json').write_text(json.dumps(candidate))
    with sqlite3.connect(stage/'data/study.db') as c:import_catalog_into(c,candidate)
    (stage/'data/QUESTION_DB_AUDIT.json').write_text(json.dumps(rebuild.audit_db(stage/'data/study.db')))
    refresh_inventory(stage,candidate)
    report=rebuild.seal(root,source,stage)
    assert report['reviewed_replacements']=={original['source_id']:adaptation['source_id']}
    adaptation['quality_review']['fingerprint']='stale';candidate['questions'][1]=adaptation
    (stage/'data/catalog.json').write_text(json.dumps(candidate))
    # Even if a stale candidate DB calls the row ready, its proof cannot waive
    # the no-regression gate.
    refresh_inventory(stage,candidate)
    with pytest.raises(ValueError,match='disabled ready questions'):rebuild.seal(root,source,stage)
