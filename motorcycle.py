"""Two-paper motorcycle preparation, using the shared versioned session engine."""
import hashlib
import json
import time
import uuid
from collections import defaultdict
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel

SUBJECT = '機車筆試'
SELECTOR_VERSION = 'motorcycle-v1'
OFFICIAL_PRACTICE = 'https://www.mvdis.gov.tw/m3-simulator-drv/'


def balanced(pool, count, seed, *, unique_families=False, concepts=None):
    """Round-robin concepts within topics, with a reproducible shuffled order."""
    buckets = defaultdict(lambda: defaultdict(list))
    for q in pool:
        buckets[q.get('motorcycle_topic', q['concept'])][q['concept']].append(q)
    rank = lambda q: hashlib.sha256((seed + q['source_id']).encode()).hexdigest()
    for topic in buckets.values():
        for group in topic.values():group.sort(key=rank)
    selected, families = [], set()
    # Each round visits each topic once, rotating its concepts independently.
    order = sorted(buckets, key=lambda t: (min((concepts.index(v) for v in buckets[t] if concepts and v in concepts), default=999), t))
    cursors = defaultdict(int)
    while len(selected) < count:
        changed = False
        for topic in order:
            groups = buckets[topic]
            names = sorted(groups, key=lambda v: (concepts.index(v) if concepts and v in concepts else 999, v))
            for _ in names:
                concept = names[cursors[topic] % len(names)]
                cursors[topic] += 1
                items = groups[concept]
                found = False
                while items:
                    q = items.pop(0)
                    family = q.get('motorcycle_family', q['source_id'])
                    if unique_families and family in families:continue
                    selected.append(q);families.add(family);changed = found = True
                    break
                if found:break
            if len(selected) == count:return selected
        if not changed:break
    return selected


def report(c, s, question):
    filters = json.loads(s['filters'])
    ids = json.loads(s['questions'])
    rows = {r['question_id']: dict(r) for r in c.execute('SELECT * FROM attempts WHERE session_id=?', (s['id'],))}
    completed = bool(c.execute('SELECT 1 FROM session_submissions WHERE session_id=?', (s['id'],)).fetchone())
    result = {'id': s['id'], 'stage': filters['motorcycle_stage'], 'completed': completed,
              'count': len(ids), 'answered': len(rows), 'created': s['created'],
              'source_diagnostic': filters.get('source_diagnostic'), 'verification': filters.get('verification', False)}
    if not completed:return result
    weak = defaultdict(lambda: {'wrong': 0, 'uncertain': 0, 'items': []})
    correct = uncertain = 0
    targeted = set(filters.get('targeted_ids', []))
    target_correct = 0
    for qid in ids:
        q = question(c, qid);a = rows.get(qid)
        ok = bool(a and a['result'] == 'correct')
        unsure = bool(a and a['confidence'] in ('guess', 'unsure'))
        correct += ok;uncertain += unsure
        if qid in targeted:target_correct += ok
        if not ok or unsure:
            w = weak[q['concept']]
            w['wrong'] += not ok;w['uncertain'] += unsure
            w['items'].append({'number': q['number'], 'stem': q['stem'], 'explanation': q['explanation'],
                               'unanswered': a is None, 'question_id': qid})
    weaknesses = [{'concept': k, **v} for k, v in weak.items()]
    weaknesses.sort(key=lambda w: (-w['wrong'], -w['uncertain'], w['concept']))
    score = round(correct / len(ids) * 100, 1)
    target_rate = round(target_correct / len(targeted) * 100, 1) if targeted else None
    general_ids = set(ids) - targeted
    general_correct = sum(rows.get(qid, {}).get('result') == 'correct' for qid in general_ids)
    result.update(score=score, uncertain=uncertain, weaknesses=weaknesses,
                  target_count=len(targeted), target_rate=target_rate,
                  general_count=len(general_ids), general_rate=round(general_correct / len(general_ids)*100, 1) if general_ids else None,
                  reached=result['stage'] == 'adaptive' and score >= 90 and uncertain <= 5 and (target_rate is None or target_rate >= 80))
    return result


def install(app, db, user, unpack, question, session):
    def history(c, uid):
        return [r for r in c.execute('SELECT * FROM sessions WHERE user_id=? ORDER BY created,rowid', (uid,))
                if json.loads(r['filters']).get('motorcycle_stage')]

    @app.get('/study/api/motorcycle/progress')
    def progress(uid=Depends(user)):
        with db() as c:
            sessions = [report(c, s, question) for s in history(c, uid)]
            count = c.execute("SELECT count(*) FROM questions WHERE active=1 AND status='ready' AND subject=?", (SUBJECT,)).fetchone()[0]
        return {'sessions': sessions, 'bank_count': count, 'video_verified': False,
                'official_url': OFFICIAL_PRACTICE, 'video_url': 'https://hpt.thb.gov.tw/', 'target_score': 90}

    class CreatePaper(BaseModel):
        stage: Literal['diagnostic', 'adaptive', 'reinforcement']
        source_diagnostic: str | None = None

    @app.post('/study/api/motorcycle/sessions')
    def create(body: CreatePaper, uid=Depends(user)):
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            previous = history(c, uid)
            source = None
            if body.stage != 'diagnostic':
                if not body.source_diagnostic:raise HTTPException(422, '請先完成診斷卷')
                source = session(c, body.source_diagnostic, uid)
                if json.loads(source['filters']).get('motorcycle_stage') != 'diagnostic':
                    raise HTTPException(422, '來源必須是診斷卷')
                source_report = report(c, source, question)
                if not source_report['completed']:raise HTTPException(409, '請先交診斷卷')
            # One diagnostic and one second paper per user; retries return the same paper.
            # Optional reinforcement is idempotent while open, new only after submission.
            matching = [s for s in previous if json.loads(s['filters'])['motorcycle_stage'] == body.stage
                        and (body.stage == 'diagnostic' or json.loads(s['filters']).get('source_diagnostic') == source['id'])]
            for s in reversed(matching):
                if body.stage != 'reinforcement' or not report(c, s, question)['completed']:
                    return {'id': s['id'], 'count': len(json.loads(s['questions']))}
            pool = [unpack(r) for r in c.execute("SELECT v.* FROM question_versions v JOIN questions q ON q.id=v.id WHERE v.active=1 AND v.status='ready' AND q.subject=?", (SUBJECT,))]
            pool = [q for q in pool if q['subject'] == SUBJECT]
            seen = {question(c, qid)['source_id'] for s in previous for qid in json.loads(s['questions'])}
            pool = [q for q in pool if q['source_id'] not in seen]
            seed = f'{uid}:{body.stage}:{len(previous)}:{SELECTOR_VERSION}'
            filters = {'subject': SUBJECT, 'motorcycle_stage': body.stage, 'selector_version': SELECTOR_VERSION,
                       'source_diagnostic': source['id'] if source else None, 'targeted_ids': [], 'verification': False}
            count = 10 if body.stage == 'reinforcement' else 50
            chosen = []
            if source:
                latest = source_report
                if body.stage == 'reinforcement':
                    children = [s for s in previous if json.loads(s['filters']).get('source_diagnostic') == source['id']]
                    complete = [report(c, s, question) for s in children if report(c, s, question)['completed']]
                    if not complete:raise HTTPException(409, '請先完成第二份補強卷')
                    latest = complete[-1]
                filters['verification'] = body.stage == 'adaptive' and latest['score'] >= 90 and latest['uncertain'] <= 5
                if not filters['verification']:
                    concepts = [w['concept'] for w in latest['weaknesses']]
                    weak_pool = [q for q in pool if q['concept'] in concepts]
                    chosen = balanced(weak_pool, min(30, count), seed, concepts=concepts)
                    filters['targeted_ids'] = [q['id'] for q in chosen]
            chosen_ids = {q['id'] for q in chosen}
            rest = [q for q in pool if q['id'] not in chosen_ids]
            chosen += balanced(rest, count-len(chosen), seed+'general', unique_families=body.stage == 'diagnostic')
            if len(chosen) != count:
                raise HTTPException(422, f'可用的未做題目不足 {count} 題，請先使用官方練習；不重複舊題充數')
            # Mix targeted and general questions; preserve their classification in filters.
            chosen.sort(key=lambda q: hashlib.sha256((seed+'order'+q['id']).encode()).hexdigest())
            sid = str(uuid.uuid4())
            c.execute('INSERT INTO sessions(id,user_id,questions,created,filters) VALUES(?,?,?,?,?)', (sid, uid, json.dumps([q['id'] for q in chosen]), time.time(), json.dumps(filters)))
            return {'id': sid, 'count': count}
