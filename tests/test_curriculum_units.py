"""Curriculum is an additive overlay: question identity and selection order survive."""
import json
import sqlite3

import pytest

from curriculum_units import classify, sync_units, unit_sources
from scripts.catalog_store import import_catalog_into
from scripts.rebuild_questions import preserve_history
from test_api import auth, client, private, submit


def ids(q):
    return {unit for unit, _ in classify(q)}


def test_articles_aliases_excerpts_and_cross_text_question():
    assert 1030 in ids(dict(subject='國語文', stem='賴和〈一桿「稱仔」〉中，秦得參的遭遇為何？'))
    assert 1030 in ids(dict(subject='國語文', stem='閱讀〈一桿稱仔〉，回答下列問題。', year=114))
    assert {1005, 1010} <= ids(dict(subject='國語文', stem='比較〈出師表〉與〈赤壁賦〉。'))
    assert 1010 in ids(dict(subject='國語文', stem='寄蜉蝣於天地，渺滄海之一粟。此句的意義為何？'))
    assert 1010 in ids(dict(subject='國語文', stem='判斷作者心境。', passage_text='蘇軾〈赤壁\n賦〉'))
    assert 1010 not in ids(dict(subject='國語文', stem='比較〈後赤壁賦〉的文章結構。'))
    assert 1005 not in ids(dict(subject='國語文', stem='下列何者正確？(A)出師表(B)赤壁賦'))
    assert not ids(dict(subject='國語文', stem='依上文回答。', concept='出師表', explanation='赤壁賦', year=112))
    assert not ids(dict(subject='物理', stem='閱讀〈出師表〉。'))


def test_content_units_can_overlap_without_using_legacy_tags():
    q = dict(subject='物理', stem='彈簧發射物體，在碰撞前後動量與力學能的變化為何？')
    assert {4002, 4004, 4005} <= ids(q)
    assert ids(q) == ids(dict(q, concept='綜合能力', year=114, number='99'))
    assert 2006 in ids(dict(subject='英語文', source_id='english-112-圖片聽解-01', stem='1.'))
    assert 2002 in ids(dict(subject='英語文', source_id='english-11321-綜合測驗-31', stem='Choose.'))
    assert 2000 in ids(dict(subject='英語文', source_id='english-114-字彙題-71', stem='Complete the word.'))
    assert 2007 in ids(dict(subject='英語文', stem='She was _____ to hear the unexpected news this morning.'))
    assert 8106 in ids(dict(subject='地理', stem='澳洲與紐西蘭的原住民族文化有哪些特色？'))
    assert 8101 not in ids(dict(subject='地理', stem='印度洋的環流方向為何？'))
    assert 9100 in ids(dict(subject='公民', stem='依行政程序法，行政處分的救濟途徑為何？'))


def test_overlay_idempotency_stale_content_and_rollback():
    c = sqlite3.connect(':memory:')
    q = dict(source_id='stable', subject='國語文', stem='〈赤壁賦〉的主旨為何？')
    sync_units(c, [q])
    before = c.execute('SELECT * FROM question_units').fetchall()
    sync_units(c, [q])
    assert c.execute('SELECT * FROM question_units').fetchall() == before
    assert unit_sources(c, 1010, '國語文') == {'stable'}
    with pytest.raises(ValueError):unit_sources(c, 1010, '物理')
    with pytest.raises(ValueError):unit_sources(c, 999999, '')
    assert unit_sources(c, 1011, '國語文') == set()
    assert unit_sources(c, 0) is None
    c.commit()
    c.execute('BEGIN')
    sync_units(c, [dict(q, stem='無法確認課文')])
    assert not c.execute('SELECT * FROM question_units').fetchall()
    c.rollback()
    assert c.execute('SELECT * FROM question_units').fetchall() == before
    sync_units(c, [dict(q, subject='APCS')])
    assert not c.execute('SELECT * FROM question_units').fetchall()


def test_api_unit_counts_filters_pagination_and_existing_order(client):
    catalog = client.get('/study/api/catalog', headers=auth()).json()
    subject = next(s for s in catalog['subjects'] if s['name'] == '數學 A')
    assert subject['units'] and 0 <= subject['unclassified'] <= subject['ready']
    unit = next(u for u in subject['units'] if u['id'] == 3002)
    params = dict(subject='數學 A', unit_id=unit['id'], limit=200)
    response = client.get('/study/api/questions', headers=auth(), params=params)
    assert response.status_code == 200
    qs = response.json()
    assert len(qs) == unit['ready'] == int(response.headers['X-Total-Count'])
    assert len({q['id'] for q in qs}) == len(qs)
    with client.app_module.db() as c:
        sources = unit_sources(c, unit['id'], '數學 A')
    original = []
    for offset in (0, 200):
        original.extend(client.get('/study/api/questions', headers=auth(), params=dict(subject='數學 A', limit=200, offset=offset)).json())
    expected = [q['id'] for q in original if q['source_id'] in sources]
    assert [q['id'] for q in qs] == expected
    paged = client.get('/study/api/questions', headers=auth(), params=dict(params, offset=1, limit=2)).json()
    assert [q['id'] for q in paged] == expected[1:3]
    q = qs[0]
    narrowed = client.get('/study/api/questions', headers=auth(), params=dict(params, year=q['year'], semester=q['semester'], exam=q['exam'])).json()
    assert narrowed and all(x['year']==q['year'] and x['semester']==q['semester'] and x['exam']==q['exam'] for x in narrowed)
    for bad in (dict(subject='物理', unit_id=3002), dict(unit_id=999999), dict(unit_id=-1)):
        assert client.get('/study/api/questions', headers=auth(), params=bad).status_code == 422
    assert client.get('/study/api/questions', headers=auth(), params=dict(subject='國語文', unit_id=1011)).json() == []
    assert client.get('/study/api/questions', params=params).status_code == 401


def test_session_filter_keeps_rank_and_historical_records(client, tmp_path):
    body = dict(subject='數學 A', unit_id=3002, count=20)
    response = client.post('/study/api/sessions', headers=auth(), json=body)
    assert response.status_code == 200, response.text
    sid = response.json()['id']
    session = client.get('/study/api/sessions/'+sid, headers=auth()).json()
    assert session['filters']['unit_id'] == 3002
    choice = next(q for q in session['questions'] if q['grading']=='auto' and q['kind'] in ('single', 'multiple'))
    attempt = submit(client, session, choice, private(client, choice['id'])['correct'])
    assert attempt.status_code == 200, attempt.text
    draft_q = next(q for q in session['questions'] if q['id'] != choice['id'])
    draft = client.put(f"/study/api/sessions/{sid}/drafts/{draft_q['id']}", headers=auth(), json=dict(answer='', note='保留的筆記', revision=0))
    assert draft.status_code == 200, draft.text
    with client.app_module.db() as c:
        selected = unit_sources(c, 3002, '數學 A')
        assert all(q['source_id'] in selected for q in session['questions'])
        baseline = c.execute('SELECT * FROM question_versions ORDER BY rowid').fetchall()
        snapshot = [tuple(r) for r in baseline]
        catalog = dict(questions=[json.loads(r['content']) for r in baseline if r['active']])
        backup = tmp_path/'before.db'
        with sqlite3.connect(backup) as saved:c.backup(saved)
        sync_units(c, catalog['questions'])
        assert [tuple(r) for r in c.execute('SELECT * FROM question_versions ORDER BY rowid')] == snapshot
        preserve_history(c, backup)
    again = client.get('/study/api/sessions/'+sid, headers=auth()).json()
    assert [q['id'] for q in again['questions']] == [q['id'] for q in session['questions']]
    assert again['attempts'][0]['id'] == attempt.json()['id']
    assert again['drafts'][draft_q['id']]['note'] == '保留的筆記'
    invalid = client.post('/study/api/sessions', headers=auth(), json=dict(body, unit_id=4002))
    assert invalid.status_code == 422
    empty = client.post('/study/api/sessions', headers=auth(), json=dict(subject='國語文', unit_id=1011))
    assert empty.status_code == 422
    # With no attempts, existing rank uses source_id. Unit selection is a
    # subsequence of this ranking, never a new sort by unit membership.
    source_ids = [q['source_id'] for q in session['questions']]
    assert source_ids == sorted(source_ids)
    # Catalog rebuild preserves existing versions and the session's stored IDs.
    with client.app_module.db() as c:
        import_catalog_into(c, catalog)
    rebuilt = client.get('/study/api/sessions/'+sid, headers=auth()).json()
    assert [q['id'] for q in rebuilt['questions']] == [q['id'] for q in session['questions']]
