"""Tests for unified question bank schema, atomic single-paper upsert,
digitized GSAT & APCS concept banks, ordered whole-paper sessions, and SQL filters.
"""
from __future__ import annotations

import json
import sqlite3
import uuid

import pytest

from question_bank import init_bank_schema, upsert_paper_package, validate_paper_package
from test_api import auth, client, private, submit


def sample_package(paper_id: str = 'gsat-999-demo', q_stem: str = '設 $x > 0$，求 $x + 1 = 3$ 之解為何？'):
    return {
        'paper': {
            'id': paper_id,
            'track': 'gsat',
            'title': '999 學年度學測 · 數學 A',
            'subject': '數學 A',
            'year': 999,
            'semester': 0,
            'exam_no': 0,
            'variant': '數學A',
            'language': '',
            'visibility': 'public',
            'owner_user_id': '1',
            'source_filename': 'demo.pdf',
            'source_sha256': 'a' * 64,
        },
        'passages': [
            {
                'id': f'{paper_id}-p2-3',
                'header': '第 2 至 3 題為題組',
                'content_md': '已知某實驗在恆溫條件下進行。',
                'figures': [],
            }
        ],
        'questions': [
            {
                'source_id': f'{paper_id}-q1',
                'paper_order': 1,
                'slot_key': 'q-001',
                'display_number': '1',
                'section_title': '第壹部分 · 單選題',
                'question_type': '單選題',
                'interaction_kind': 'single',
                'stem': q_stem,
                'choices': [
                    {'label': '1', 'value': '1', 'text': '1'},
                    {'label': '2', 'value': '2', 'text': '2'},
                    {'label': '3', 'value': '3', 'text': '3'},
                ],
                'correct': ['2'],
                'answer': '2',
                'grading': 'auto',
                'concept': '數與式、多項式',
                'images': [],
                'status': 'ready',
            },
            {
                'source_id': f'{paper_id}-q2',
                'paper_order': 2,
                'slot_key': 'q-002',
                'display_number': '2',
                'section_title': '第壹部分 · 選填題',
                'question_type': '選填題',
                'interaction_kind': 'fill',
                'stem': '若 $a + b = 10$ 且 $a = 3$，則 $b$ 之值為多少？',
                'choices': [],
                'correct': ['7'],
                'answer': '7',
                'grading': 'auto',
                'concept': '數與式、多項式',
                'passage_id': f'{paper_id}-p2-3',
                'images': [],
                'status': 'ready',
            },
        ],
    }


def test_validate_paper_package_rejects_pua_placeholders_and_full_page_scans(tmp_path):
    pkg = sample_package()
    assert validate_paper_package(pkg, rendered_dir=tmp_path) == []

    bad_pua = sample_package(q_stem='已知 a \uf03e 0，試求最小值為何？')
    assert any('PUA' in e for e in validate_paper_package(bad_pua, rendered_dir=tmp_path))

    bad_placeholder = sample_package(q_stem='請依下方原卷作答第 1 題。')
    assert any('placeholder' in e for e in validate_paper_package(bad_placeholder, rendered_dir=tmp_path))

    bad_scan = sample_package()
    bad_scan['questions'][0]['images'] = ['page-1.png']
    assert any('full-page scan' in e for e in validate_paper_package(bad_scan, rendered_dir=tmp_path))

    bad_dup = sample_package()
    bad_dup['questions'][1]['slot_key'] = 'q-001'
    assert any('duplicate slot_key' in e for e in validate_paper_package(bad_dup, rendered_dir=tmp_path))


def test_atomic_single_paper_upsert_preserves_history_and_other_papers(client):
    app = client.app_module
    pkg1 = sample_package('gsat-998-demo')
    with app.db() as c:
        res1 = upsert_paper_package(c, pkg1)
        assert res1 == {'paper_id': 'gsat-998-demo', 'total': 2, 'ready': 2}

    # Start a whole-paper session and submit question 1 and fill question 2
    s_resp = client.post(
        '/study/api/sessions',
        headers=auth(),
        json={'track': 'gsat', 'mode': 'paper', 'paper_id': 'gsat-998-demo'},
    )
    assert s_resp.status_code == 200, s_resp.text
    sid = s_resp.json()['id']
    sess = client.get(f'/study/api/sessions/{sid}', headers=auth()).json()
    assert [q['display_number'] for q in sess['questions']] == ['1', '2']
    assert sess['questions'][1]['passage_text']

    a1 = submit(client, sess, sess['questions'][0], ['2']).json()
    assert a1['method'] == 'auto' and a1['result'] == 'correct'
    a2 = submit(client, sess, sess['questions'][1], ' 7 ').json()
    assert a2['method'] == 'auto' and a2['result'] == 'correct'

    # Now revise question 1 via single-paper upsert: old attempt version stays intact & other papers untouched
    pkg2 = sample_package('gsat-998-demo', q_stem='修訂後題幹：設 $x > 0$，求 $x + 1 = 3$ 之解為何？')
    with app.db() as c:
        before_term = c.execute("SELECT count(*) FROM exam_papers WHERE track='term'").fetchone()[0]
        upsert_paper_package(c, pkg2)
        after_term = c.execute("SELECT count(*) FROM exam_papers WHERE track='term'").fetchone()[0]
        assert before_term == after_term

    hist = client.get('/study/api/history', headers=auth()).json()
    old_q1 = next(h for h in hist if h['id'] == a1['id'])
    assert '修訂後題幹' not in old_q1['question']['stem']


def test_gsat_and_apcs_papers_ordered_and_digitized(client):
    # GSAT: 35 full electronic papers, ordered 1..20 for 114 Math A, no PUA chars, no answers leaked
    gsat_papers = client.get('/study/api/papers?track=gsat', headers=auth('2')).json()
    assert len(gsat_papers['papers']) == 35
    math114 = next(p for p in gsat_papers['papers'] if p['id'] == 'gsat-114-math-a')
    assert math114['ready_count'] == 20

    s_gsat = client.post(
        '/study/api/sessions',
        headers=auth('2'),
        json={'track': 'gsat', 'mode': 'paper', 'paper_id': 'gsat-114-math-a'},
    )
    assert s_gsat.status_code == 200, s_gsat.text
    sess = client.get(f"/study/api/sessions/{s_gsat.json()['id']}", headers=auth('2')).json()
    assert [int(q['display_number']) for q in sess['questions']] == list(range(1, 21))
    for q in sess['questions']:
        assert not any('\ue000' <= ch <= '\uf8ff' for ch in q['stem'])
        assert not {'answer', 'correct', 'explanation'} & q.keys()

    # GSAT integrated Natural science sub-subject filtering works via SQL
    nat_phy = client.get('/study/api/questions?track=gsat&subject=自然&sub_subject=物理&limit=50', headers=auth('2')).json()
    assert len(nat_phy) >= 10
    assert all(q['subject'] == '自然' and q['sub_subject'] == '物理' for q in nat_phy)

    # FTS5 keyword search works cleanly
    fts_res = client.get('/study/api/questions?track=gsat&q=獨立', headers=auth('2')).json()
    assert len(fts_res) >= 1

    # APCS concept papers: owner ('1') gets all 6 papers (178 questions, incl. 43 adapted Python 3) with 0 images; other user ('2') gets []
    assert client.get('/study/api/papers?track=apcs', headers=auth('2')).json()['papers'] == []
    apcs_papers = client.get('/study/api/papers?track=apcs', headers=auth('1')).json()['papers']
    assert len(apcs_papers) == 6
    assert sum(p['ready_count'] for p in apcs_papers) == 178

    py_paper = next(p for p in apcs_papers if p['id'] == 'apcs-concept-2025-sample-python')
    adapted_py = next(p for p in apcs_papers if p['id'] == 'apcs-concept-adapted-python')
    assert adapted_py['ready_count'] == 43
    s_apcs = client.post(
        '/study/api/sessions',
        headers=auth('1'),
        json={'track': 'apcs', 'mode': 'paper', 'paper_id': py_paper['id']},
    )
    assert s_apcs.status_code == 200
    apcs_sess = client.get(f"/study/api/sessions/{s_apcs.json()['id']}", headers=auth('1')).json()
    assert [int(q['display_number']) for q in apcs_sess['questions']] == list(range(1, 31))
    assert all(q['images'] == [] for q in apcs_sess['questions'])
    assert all('請依下方原卷作答' not in q['stem'] for q in apcs_sess['questions'])
    assert any('```python' in q['stem'] for q in apcs_sess['questions'])

    # Term whole-paper mode: 114-1-2 Earth Science has 50 ordered questions 1..50 without duplicates
    term_papers = client.get('/study/api/papers?track=term&subject=地科&year=114&semester=1&exam=2', headers=auth('1')).json()['papers']
    assert len(term_papers) == 1
    assert term_papers[0]['ready_count'] == 50
    s_term = client.post(
        '/study/api/sessions',
        headers=auth('1'),
        json={'track': 'term', 'mode': 'paper', 'paper_id': term_papers[0]['id']},
    )
    assert s_term.status_code == 200
    term_sess = client.get(f"/study/api/sessions/{s_term.json()['id']}", headers=auth('1')).json()
    assert [int(q['display_number']) for q in term_sess['questions']] == list(range(1, 51))
