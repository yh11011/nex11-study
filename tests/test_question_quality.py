import copy
import pytest
from scripts.apply_question_reviews import compile_reviews
from scripts.question_quality import quality_problem


def sample():
    return {'source_id': 'sample', 'source_sha256': 'source-hash',
            'body': '下列哪一個數字是偶數？\n(1) 2\n(2) 3', 'stem': '下列哪一個數字是偶數？',
            'kind': 'single', 'options': ['1', '2'], 'correct': ['1'],
            'answer': '2', 'explanation': '2可被2整除。', 'grading': 'auto',
            'images': [], 'answer_images': [], 'status': 'ready', 'issue': '',
            'content_origin': 'original'}


def review(q):
    return {'question': copy.deepcopy(q), 'evidence': {'source_sha256': 'source-hash',
            'content': 'source stem checked', 'answer': '2 is even', 'pages': [1]}}


def test_review_bound_to_content_and_answer():
    q = sample()
    result, report = compile_reviews({'questions': [q]}, {'sample': review(q)})
    checked = result['questions'][0]
    assert not quality_problem(checked, True)
    assert report['counts'] == {'verified': 1}
    for field, value in [('correct', ['2']), ('body', 'Changed'), ('source_sha256', 'other')]:
        changed = copy.deepcopy(checked)
        changed[field] = value
        assert quality_problem(changed, True)
    assert 'evidence' not in checked


def test_adaptation_preserves_original_and_has_separate_id():
    q = sample()
    r = review(q)
    r['question'].update(source_id='sample-adapted', original_source_id='sample', content_origin='adapted')
    result, _ = compile_reviews({'questions': [q]}, {'sample': r})
    old, new = result['questions']
    assert old['source_id'] == 'sample' and old['status'] == 'disputed'
    assert new['source_id'] == 'sample-adapted' and new['status'] == 'ready'
    r['question']['source_id'] = 'sample'
    with pytest.raises(ValueError):
        compile_reviews({'questions': [q]}, {'sample': r})


def test_missing_reviews_not_called_verified_and_strict_mode_disables():
    q = sample()
    result, report = compile_reviews({'questions': [q]}, {}, True)
    assert report['counts'] == {'pending': 1}
    assert result['questions'][0]['status'] == 'disputed'
    assert quality_problem(result['questions'][0], True)
    assert q['status'] == 'ready'


def test_stale_source_missing_evidence_and_images_rejected():
    q = sample()
    for key, value in [('source_sha256', 'changed'), ('answer', ''), ('pages', [])]:
        r = review(q)
        r['evidence'][key] = value
        with pytest.raises(ValueError):
            compile_reviews({'questions': [q]}, {'sample': r})
    r = review(q)
    r['question']['images'] = ['private.png']
    with pytest.raises(ValueError):
        compile_reviews({'questions': [q]}, {'sample': r})


def test_numeric_options_do_not_confuse_function_arguments_with_labels():
    from scripts.audit_question_db import audit_question
    q = sample()
    q['body'] += ' 函數 f(a) 與 f(b) 的值相等。'
    assert not audit_question(q)
