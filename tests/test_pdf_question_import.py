import copy
import hashlib

import fitz
import pytest

from scripts.import_pdf_questions import coverage_report, extract_records, merge_records


def fixture(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 100), '1. What is two plus two?')
    page.insert_text((60, 140), '(A) Three (B) Four')
    page = doc.new_page()
    page.insert_text((60, 100), 'Answer: B')
    path = tmp_path / 'original.pdf'
    doc.save(path)
    doc.close()
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    paper = {'id':'term-sample', 'source_filename':'sample.pdf', 'source_sha256':sha,
             'subject':'math', 'year':113, 'semester':2, 'exam':1,
             'assets':[{'path':'original.pdf'}]}
    layout = {'source_filename':'sample.pdf', 'source_sha256':sha,
              'review_status':'boundaries_verified', 'question_pages':[1],
              'questions':[{'key':'single-1', 'number':'1', 'kind':'single', 'options':['A','B'],
                            'regions':[{'page':1, 'rect':[0,0,1,0.5]}]}]}
    return paper, layout


def test_pdf_import_preserves_source_but_never_promotes_unreviewed_content(tmp_path):
    paper, layout = fixture(tmp_path)
    records = extract_records(paper, layout, tmp_path, tmp_path/'rendered')
    q = records[0]
    assert q['source_id'] == 'term-sample-pdf-single-1'
    assert 'two plus two' in q['body'] and 'Answer:' not in q['body']
    assert q['status'] == 'disputed'
    assert q['grading'] == 'record' and q['correct'] == [] and q['answer'] == ''
    assert (tmp_path/'rendered'/q['images'][0]).is_file()
    assert q['source_sha256'] == paper['source_sha256']


def test_import_is_idempotent_and_preserves_later_reviews(tmp_path):
    paper, layout = fixture(tmp_path)
    records = extract_records(paper, layout, tmp_path, tmp_path/'rendered')
    catalog = merge_records({'questions':[]}, records)
    catalog['questions'][0]['body'] = 'Later corrected transcription'
    assert merge_records(catalog, records) == catalog
    changed = copy.deepcopy(records)
    changed[0]['source_regions'][0]['rect'] = [0,0,1,0.9]
    with pytest.raises(ValueError, match='source changed'):
        merge_records(catalog, changed)


@pytest.mark.parametrize('mutation', ['source', 'hash', 'answer_page', 'out_of_bounds', 'duplicates', 'unreviewed'])
def test_pdf_import_fails_closed_on_bad_evidence(tmp_path, mutation):
    paper, layout = fixture(tmp_path)
    if mutation == 'source': layout['source_filename'] = 'other.pdf'
    if mutation == 'hash': (tmp_path/'original.pdf').write_bytes(b'changed')
    if mutation == 'answer_page': layout['questions'][0]['regions'][0]['page'] = 2
    if mutation == 'out_of_bounds': layout['questions'][0]['regions'][0]['rect'] = [-1,0,1,1]
    if mutation == 'duplicates': layout['questions'].append(layout['questions'][0])
    if mutation == 'unreviewed': layout['review_status'] = 'pending'
    with pytest.raises(ValueError):
        extract_records(paper, layout, tmp_path, tmp_path/'rendered')


def test_coverage_requires_questions_and_database_not_only_paper_presence(tmp_path):
    paper, layout = fixture(tmp_path)
    q = extract_records(paper, layout, tmp_path, tmp_path/'rendered')[0]
    report = coverage_report({'questions':[]}, [paper], [layout])
    assert not report['passed'] and report['missing_papers'] == ['sample.pdf']
    # An arbitrary placeholder on the same paper does not satisfy question coverage.
    report = coverage_report({'questions':[dict(q, source_id='placeholder')]}, [paper], [layout])
    assert not report['passed'] and not report['missing_papers'] and report['missing_pdf_questions']
    report = coverage_report({'questions':[q]}, [paper], [layout], set())
    assert not report['passed'] and report['missing_database_questions']
    report = coverage_report({'questions':[q]}, [paper], [layout], {q['source_id']})
    assert report['passed'] and report['content_review_complete'] is False


def test_cli_stages_complete_catalog_and_replaces_page_only_navigation(tmp_path):
    import json
    from scripts.import_pdf_questions import run
    paper, layout = fixture(tmp_path)
    paper.update(question_index='exam-index/sample.json', question_count=2,answer_status='not_supplied')
    paper['assets'][0].update(name='完整原卷（含來源所附答案）',pages=2)
    (tmp_path/'material-inventory.json').write_text('{}')
    (tmp_path/'exam-index').mkdir()
    (tmp_path/'exam-index/sample.json').write_text(json.dumps([{'id':'page-1'},{'id':'answer-page'}]))
    (tmp_path/'term.json').write_text(json.dumps([paper]))
    (tmp_path/'exam-materials-report.json').write_text(json.dumps({'counts':{'term_indexed_records':999}}))
    (tmp_path/'term-pdf-layouts.json').write_text(json.dumps({'papers':[layout]}))
    catalog = tmp_path/'catalog.json'
    catalog.write_text(json.dumps({'papers':[], 'questions':[]}))
    report = run(catalog, tmp_path, tmp_path/'rendered', tmp_path/'report.json')
    assert report['passed'] and report['reviewed_pdf_questions'] == 1
    index = json.loads((tmp_path/'exam-index/sample.json').read_text())
    assert len(index) == 1 and index[0]['id'] == 'term-sample-pdf-single-1'
    assert index[0]['content_status'] == 'source_reference'
    assert json.loads((tmp_path/'term.json').read_text())[0]['question_count'] == 1
    assert json.loads((tmp_path/'exam-materials-report.json').read_text())['counts']['term_indexed_records'] == 1
    from scripts.material_inventory import validate_inventory
    papers=json.loads((tmp_path/'term.json').read_text())
    validate_inventory(json.loads(catalog.read_text()),papers,json.loads((tmp_path/'material-inventory.json').read_text()),tmp_path/'rendered')
    assert papers[0]['assets'][0]['name']=='完整原卷（來源未附答案）'
    assert json.loads((tmp_path/'exam-materials-report.json').read_text())['term_missing_source_answers']==['sample.pdf']
    before = catalog.read_bytes()
    run(catalog, tmp_path, tmp_path/'rendered', tmp_path/'report.json')
    assert catalog.read_bytes() == before


def test_coverage_rejects_lost_layouts_and_changed_question_regions(tmp_path):
    paper, layout = fixture(tmp_path)
    q = extract_records(paper, layout, tmp_path, tmp_path/'rendered')[0]
    report = coverage_report({'questions':[q]}, [paper], [])
    assert not report['passed'] and report['unmapped_pdf_questions']
    q['source_regions'] = [{'page':2, 'rect':[0,0,1,1]}]
    report = coverage_report({'questions':[q]}, [paper], [layout])
    assert not report['passed'] and report['stale_pdf_questions']


def test_pdf_import_preflights_all_metadata_targets(tmp_path):
    import json
    from scripts.import_pdf_questions import run
    paper,layout=fixture(tmp_path)
    paper.update(question_index='absent-directory/index.json',question_count=99)
    (tmp_path/'term.json').write_text(json.dumps([paper]))
    (tmp_path/'term-pdf-layouts.json').write_text(json.dumps({'papers':[layout]}))
    catalog=tmp_path/'catalog.json';catalog.write_text(json.dumps({'papers':[],'questions':[]}))
    old=catalog.read_bytes();old_term=(tmp_path/'term.json').read_bytes()
    with pytest.raises(ValueError,match='Invalid publication target'):
        run(catalog,tmp_path,tmp_path/'rendered',tmp_path/'report.json')
    assert catalog.read_bytes()==old and (tmp_path/'term.json').read_bytes()==old_term


def test_pdf_import_rejects_a_concurrently_published_catalog(tmp_path,monkeypatch):
    import json
    from scripts import file_publication
    from scripts.import_pdf_questions import run
    paper,layout=fixture(tmp_path)
    paper.update(question_index='exam-index/sample.json',question_count=0)
    (tmp_path/'exam-index').mkdir()
    (tmp_path/'term.json').write_text(json.dumps([paper]))
    (tmp_path/'term-pdf-layouts.json').write_text(json.dumps({'papers':[layout]}))
    catalog=tmp_path/'catalog.json';catalog.write_text(json.dumps({'papers':[],'questions':[]}))
    publication=file_publication.publish_files
    def concurrent(updates,journal,**kwargs):
        catalog.write_bytes(b'{"papers":[],"questions":[],"newer_publication":true}')
        return publication(updates,journal,**kwargs)
    monkeypatch.setattr(file_publication,'publish_files',concurrent)
    with pytest.raises(ValueError,match='metadata changed'):
        run(catalog,tmp_path,tmp_path/'rendered',tmp_path/'report.json')
    assert json.loads(catalog.read_text())['newer_publication'] is True
    assert not (tmp_path/'exam-index/sample.json').exists()
