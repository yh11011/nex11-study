import copy
import hashlib

import fitz
import pytest

from scripts.repair_question_materials import repair
from scripts.visual_materials import visual_problem
from scripts.audit_question_db import audit_question
from scripts.extract_question_text import enrich_question


def source(tmp_path):
    directory=tmp_path/'source/高二歷屆md版/原始PDF';directory.mkdir(parents=True)
    doc=fitz.open();p=doc.new_page();p.insert_text((40,70),'1. Which circuit in the diagram is correct?')
    p.draw_rect(fitz.Rect(100,100,200,180));p=doc.new_page();p.insert_text((40,70),'Reference answer page')
    path=directory/'paper.pdf';doc.save(path);doc.close()
    return tmp_path/'source',path


def question(path):
    return {'source_id':'physics-113-1','source':'paper.pdf','source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'body':'下圖為電路，請根據附圖計算電流與電壓的關係。','stem':'下圖為電路，請根據附圖計算電流與電壓的關係。',
            'kind':'written','options':[],'correct':[],'answer':'依原卷核對','status':'ready','grading':'self',
            'crop_rects':[[1,20,30,300,200]],'answer_page':2,'images':[]}


def test_source_bound_figures_survive_text_enrichment_and_detect_tampering(tmp_path,monkeypatch):
    root,pdf=source(tmp_path);q=question(pdf);rendered=tmp_path/'rendered';monkeypatch.setenv('STUDY_RENDERED',str(rendered))
    result,report=repair({'questions':[q]},root,rendered);checked=result['questions'][0]
    assert report['restored_figures']==[q['source_id']] and checked['status']=='ready'
    assert not visual_problem(checked) and not audit_question(checked)
    enrich_question(root,checked,{})
    assert checked['images'] and not visual_problem(checked)
    image=rendered/checked['images'][0];image.write_bytes(b'changed')
    assert visual_problem(checked) and audit_question(checked)
    assert q['images']==[]


@pytest.mark.parametrize('mode',['source_changed','answer_page','out_of_bounds'])
def test_source_crop_fail_closed(tmp_path,mode):
    root,pdf=source(tmp_path);q=question(pdf)
    if mode=='source_changed':q['source_sha256']='0'*64
    if mode=='answer_page':q['crop_rects'][0][0]=2
    if mode=='out_of_bounds':q['crop_rects'][0][3]=10000
    with pytest.raises(ValueError):repair({'questions':[q]},root,tmp_path/'rendered')


def test_listening_instructions_stay_preserved_but_cannot_be_published(tmp_path):
    q={'source_id':'english-113-聽力題-01','body':'Part 2. Listen to the question and choose the best response.',
       'kind':'written','status':'ready','options':[],'correct':[],'answer':'未提供','images':[]}
    result,report=repair({'questions':[q]},tmp_path,tmp_path/'rendered')
    assert result['questions'][0]['status']=='disputed'
    assert result['questions'][0]['body']==q['body']
    assert report['missing_audio']==[q['source_id']]
    assert any('聽力' in finding for finding in audit_question(q))


def test_reviewed_figures_reproduce_in_fresh_rebuild_without_changing_fingerprint(tmp_path,monkeypatch):
    from scripts.apply_question_reviews import materialize_review_assets
    from scripts.question_quality import fingerprint
    root,pdf=source(tmp_path);rendered=tmp_path/'initial'
    result,_=repair({'questions':[question(pdf)]},root,rendered)
    checked=result['questions'][0];before=copy.deepcopy(checked);bound=fingerprint(checked)
    fresh=tmp_path/'fresh';monkeypatch.setenv('STUDY_RENDERED',str(fresh))
    materialize_review_assets({checked['source_id']:{'question':checked}},root,fresh)
    assert checked==before and fingerprint(checked)==bound
    assert not visual_problem(checked)
    assert (fresh/checked['images'][0]).read_bytes()==(rendered/checked['images'][0]).read_bytes()


@pytest.mark.parametrize('mode',['source','crop','png_hash'])
def test_materializing_reviewed_assets_rejects_stale_or_changed_proof(tmp_path,mode):
    from scripts.apply_question_reviews import materialize_review_assets
    root,pdf=source(tmp_path)
    result,_=repair({'questions':[question(pdf)]},root,tmp_path/'initial');checked=result['questions'][0]
    if mode=='source':checked['source_sha256']='f'*64
    elif mode=='crop':checked['visual_materials'][0]['regions'][0][2]+=10
    else:checked['visual_materials'][0]['sha256']='e'*64
    with pytest.raises(ValueError):materialize_review_assets({checked['source_id']:{'question':checked}},root,tmp_path/'fresh')


def test_reviewed_redaction_removes_source_answer_without_modifying_pdf(tmp_path,monkeypatch):
    from scripts.apply_question_reviews import materialize_review_assets
    root,pdf=source(tmp_path)
    with fitz.open(pdf) as doc:
        doc[0].insert_text((120,130),'KEY');doc.saveIncr()
    original=pdf.read_bytes();q=question(pdf);q['figure_redactions']=[[1,110,110,170,145]]
    rendered=tmp_path/'redacted';result,_=repair({'questions':[q]},root,rendered);checked=result['questions'][0]
    proof=checked['visual_materials'][0];assert proof['redactions']==q['figure_redactions']
    assert pdf.read_bytes()==original
    fresh=tmp_path/'fresh';monkeypatch.setenv('STUDY_RENDERED',str(fresh))
    materialize_review_assets({checked['source_id']:{'question':checked}},root,fresh)
    assert not visual_problem(checked)
    # Compare a document region containing the printed key, not just PNG bytes.
    raster=fitz.Pixmap(str(fresh/checked['images'][0]));box=fitz.IRect(180,160,300,230)
    assert all(raster.pixel(x,y)==(255,255,255) for y in range(box.y0,box.y1) for x in range(box.x0,box.x1))
    unmasked=question(pdf);plain,_=repair({'questions':[unmasked]},root,tmp_path/'plain')
    assert plain['questions'][0]['images']!=checked['images']


@pytest.mark.parametrize('mask',[[1,10,40,100,100],[2,40,40,100,100]])
def test_redactions_must_belong_to_a_single_reviewed_crop(tmp_path,mask):
    root,pdf=source(tmp_path);q=question(pdf);q['figure_redactions']=[mask]
    with pytest.raises(ValueError):repair({'questions':[q]},root,tmp_path/'rendered')
