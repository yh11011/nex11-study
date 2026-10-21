import copy

import pytest

from scripts.material_inventory import (AUDIO_MISSING,ANSWER_MISSING,ANSWER_PENDING,
    inventory,sync_papers,validate_inventory,refresh_exam_report)
from scripts.repair_question_materials import repair


def paper(status='unconfirmed'):
    return {'id':'paper','source_filename':'paper.pdf','source_sha256':'abc','answer_status':status,
            'answer_page_hints':[2],'question_count':1,'material_flags':[],
            'assets':[{'name':'完整原卷（含來源所附答案）','pages':3}]}


def catalog():
    return {'questions':[{'source_id':'english-聽力-01','source_sha256':'abc','status':'disputed',
                          'kind':'single','body':'聽力說明','answer':'','correct':[],'images':[]}]}


def test_inventory_keeps_disabled_missing_materials_across_rebuild(tmp_path):
    cat=catalog();before=copy.deepcopy(cat)
    first,event=repair(cat,tmp_path,tmp_path)
    second,again=repair(first,tmp_path,tmp_path)
    assert first==second==before
    assert event['missing_audio']==again['missing_audio']==['english-聽力-01']
    assert again['newly_quarantined_audio']==[]
    report=inventory(second,[paper()],tmp_path)
    assert report['counts']['missing_audio']==report['counts']['choice_key_unverified']==1
    assert report['counts']['reference_text_missing']==1
    assert report['counts']['ready_choice_key_unverified']==0
    validate_inventory(second,[paper()],report,tmp_path,{'active_questions':1,'ready_questions':0})
    for change in ('catalog','paper','report','db'):
        c=copy.deepcopy(second);p=[paper()];r=copy.deepcopy(report);db={'active_questions':1,'ready_questions':0}
        if change=='catalog':c['questions'][0]['answer']='reference'
        elif change=='paper':p[0]['question_count']=2
        elif change=='report':r['counts']['missing_audio']=0
        else:db['ready_questions']=1
        with pytest.raises(ValueError):validate_inventory(c,p,r,tmp_path,db)


def test_paper_hints_do_not_certify_answers_and_inputs_are_preserved():
    original=[paper()];before=copy.deepcopy(original)
    synced=sync_papers(original,catalog(),{})
    assert original==before
    assert ANSWER_PENDING in synced[0]['material_flags'] and AUDIO_MISSING in synced[0]['material_flags']
    assert synced[0]['assets'][0]['name']=='完整原卷（答案範圍待核對）'
    missing=sync_papers([paper('not_supplied')],catalog(),{})[0]
    assert ANSWER_MISSING in missing['material_flags']
    assert missing['assets'][0]['name']=='完整原卷（來源未附答案）'
    proof={'abc':{'source_filename':'paper.pdf','answer_status':'source_attached','answer_pages':[2]}}
    assert AUDIO_MISSING in sync_papers(synced,{'questions':[]},proof)[0]['material_flags']
    proof['abc']['audio_status']='not_required'
    complete=sync_papers(synced,{'questions':[]},proof)[0]
    assert complete['material_flags']==[]
    assert complete['assets'][0]['name']=='完整原卷（含來源所附答案）'


@pytest.mark.parametrize('change',['filename','range','boolean','missing_pages','contradiction'])
def test_paper_evidence_rejects_invalid_source_and_pages(change):
    proof={'source_filename':'paper.pdf','answer_status':'source_attached','answer_pages':[2]}
    if change=='filename':proof['source_filename']='other.pdf'
    elif change=='range':proof['answer_pages']=[4]
    elif change=='boolean':proof['answer_pages']=[True]
    elif change=='missing_pages':proof['answer_pages']=[]
    else:proof['answer_status']='not_supplied'
    with pytest.raises(ValueError):sync_papers([paper()],catalog(),{'abc':proof})


def test_duplicate_ids_and_database_mismatch_fail_closed(tmp_path):
    cat=catalog();cat['questions']*=2
    with pytest.raises(ValueError,match='Duplicate'):inventory(cat,[],tmp_path)


def test_exam_report_replaces_stale_counters_without_changing_original():
    old={'counts':{'term_indexed_records':999,'term_markdown_questions':0},'term_missing_source_answers':['stale']}
    papers=sync_papers([paper('not_supplied')],catalog(),{})
    result=refresh_exam_report(old,papers,{'passed':True,'markdown_questions':1},[{'question_count':2}])
    assert old['counts']['term_indexed_records']==999
    assert result['counts']['term_indexed_records']==result['counts']['term_markdown_questions']==1
    assert result['counts']['gsat_indexed_questions']==2
    assert result['term_missing_source_answers']==result['term_papers_missing_audio']==['paper.pdf']
    assert result['term_answer_scope_unconfirmed']==[]


def test_repair_script_runs_directly_without_pythonpath(tmp_path):
    import json,os,subprocess,sys
    from pathlib import Path
    script=Path(__file__).resolve().parents[1]/'scripts/repair_question_materials.py'
    source=tmp_path/'catalog.json';source.write_text(json.dumps(catalog()))
    env=dict(os.environ);env.pop('PYTHONPATH',None)
    subprocess.run([sys.executable,str(script),'--catalog',str(source),'--output',str(tmp_path/'candidate.json'),
                    '--rendered',str(tmp_path),'--source',str(tmp_path),'--report',str(tmp_path/'report.json')],
                   cwd=tmp_path,env=env,check=True,capture_output=True)
    assert json.loads((tmp_path/'report.json').read_text())['missing_audio']==['english-聽力-01']


def test_audio_evidence_cannot_hide_known_missing_question_audio():
    proof={'abc':{'source_filename':'paper.pdf','audio_status':'not_required'}}
    with pytest.raises(ValueError,match='contradicts'):sync_papers([paper()],catalog(),proof)
    p=paper();p['material_flags']=[AUDIO_MISSING]
    assert AUDIO_MISSING in sync_papers([p],{'questions':[]},{})[0]['material_flags']
    assert AUDIO_MISSING not in sync_papers([p],{'questions':[]},proof)[0]['material_flags']
