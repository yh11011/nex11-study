"""Batch grading uses isolated databases and never writes production answers."""
import uuid

from test_api import client, auth, start, private, submit


def batch(client, session, answers, submission_id=None, user='1001'):
    payload = {'submission_id': submission_id or str(uuid.uuid4()), 'answers': answers}
    return client.post(f"/study/api/sessions/{session['id']}/submit", headers=auth(user), json=payload)


def choice(session):
    return next(q for q in session['questions'] if q['kind'] == 'single')


def test_batch_atomic_retry_and_lock(client):
    s = start(client)
    q = choice(s)
    written = next(q for q in s['questions'] if q['kind'] == 'written')
    draft_url = f"/study/api/sessions/{s['id']}/drafts/{q['id']}"
    answer = private(client, q['id'])['correct']
    assert client.put(draft_url, headers=auth(), json={'answer': answer}).status_code == 200
    bad = {q['id']: {'answer': answer}, written['id']: {'answer': ''}}
    assert batch(client, s, bad).status_code == 422
    with client.app_module.db() as c:
        assert c.execute('SELECT count(*) FROM attempts').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM session_submissions').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM drafts').fetchone()[0] == 1
    payload = {q['id']: {'answer': answer}, written['id']: {'answer': 'paper calculation'}}
    key = str(uuid.uuid4())
    result = batch(client, s, payload, key)
    assert result.status_code == 200, result.text
    assert result.json()['completed'] is True
    assert len(result.json()['attempts']) == 2
    assert batch(client, s, payload, key).json() == result.json()
    assert batch(client, s, {q['id']: {'answer': answer}}, key).status_code == 409
    assert batch(client, s, payload).status_code == 409
    assert client.put(draft_url, headers=auth(), json={'answer': answer}).status_code == 409
    unanswered = next(x for x in s['questions'] if x['id'] not in payload)
    assert submit(client, s, unanswered, ['A']).status_code == 409
    loaded = client.get('/study/api/sessions/' + s['id'], headers=auth()).json()
    assert loaded['completed'] is True and loaded['drafts'] == {}
    assert client.get('/study/api/sessions', headers=auth()).json()[0]['completed'] is True
    stats = client.get('/study/api/analytics', headers=auth()).json()
    assert stats['attempts'] == 2
    pending = next(a for a in result.json()['attempts'] if a['method'] == 'self')
    assert client.patch('/study/api/attempts/' + pending['id'], headers=auth(), json={'result': 'partial'}).status_code == 200


def test_batch_validation_ownership_and_legacy(client):
    s = start(client)
    q = choice(s)
    valid = {q['id']: {'answer': [q['options'][0]]}}
    assert batch(client, s, valid, user='1002').status_code == 404
    assert batch(client, s, {}).status_code == 422
    assert batch(client, s, {'foreign-question': {'answer': ['A']}}).status_code == 422
    assert batch(client, s, {q['id']: {'answer': ['Z']}}).status_code == 422
    assert submit(client, s, q, [q['options'][0]]).status_code == 200
    assert batch(client, s, valid).status_code == 409
    result = batch(client, s, {})
    assert result.status_code == 200
    assert len(result.json()['attempts']) == 1


def test_batch_id_cannot_be_reused_for_another_session(client):
    first, second = start(client), start(client)
    key = str(uuid.uuid4())
    q = choice(first)
    assert batch(client, first, {q['id']: {'answer': [q['options'][0]]}}, key).status_code == 200
    q2 = choice(second)
    assert batch(client, second, {q2['id']: {'answer': [q2['options'][0]]}}, key).status_code == 409
    with client.app_module.db() as c:
        assert c.execute('SELECT count(*) FROM attempts WHERE session_id=?', (second['id'],)).fetchone()[0] == 0
