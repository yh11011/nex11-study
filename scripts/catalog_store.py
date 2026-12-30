"""Transactional catalog versioning shared by the API and staged rebuilds.

The caller owns the connection and commit. User records and historical question
versions are never replaced or deleted.
"""
import hashlib
import json
import re
import time
from scripts.audit_question_db import audit_question
from scripts.question_quality import quality_problem
from curriculum_units import sync_units
from question_bank import sync_catalog_index


def extract_difficulty_number(diff_str: str) -> str:
    if not diff_str:
        return ""
    m = re.search(r"([1-6])\s*/\s*6", diff_str) or re.search(r"([1-6])\s*級", diff_str)
    if m:
        return m.group(1)
    stars = diff_str.count("★")
    if stars > 0:
        return str(stars)
    m_digit = re.search(r"[1-6]", diff_str)
    if m_digit:
        return m_digit.group(0)
    return re.sub(r"[★☆]", "", diff_str).strip()


def import_catalog_into(c, catalog):
    ids=[q['source_id'] for q in catalog['questions']]
    if len(ids)!=len(set(ids)):
        raise ValueError('Duplicate source IDs in catalog')
    c.execute('UPDATE question_versions SET active=0')
    c.execute('UPDATE questions SET active=0')
    now = time.time()
    indexed_items = []
    for original in catalog['questions']:
        q = dict(original)
        if 'difficulty' in q:
            q['difficulty'] = extract_difficulty_number(str(q['difficulty']))
        prior_parts = [p.strip() for p in str(q.get('issue', '')).split('；') if p.strip() and not p.startswith('匯入檢查未通過')]
        problems = audit_question(q)
        review_problem = quality_problem(q, catalog.get('require_quality_review', False))
        if review_problem:
            problems.append(review_problem)
        if problems:
            q['status'] = 'disputed'
            guard = '匯入檢查未通過：' + '；'.join(problems)
            q['issue'] = ('；'.join(prior_parts) + '；' + guard).strip('；') if prior_parts else guard
        else:
            q['issue'] = '；'.join(prior_parts)
            if not prior_parts and q.get('text_status') != 'image_fallback':
                q['status'] = 'ready'
        payload = json.dumps(q, ensure_ascii=False, sort_keys=True)
        version = hashlib.sha256(payload.encode()).hexdigest()[:16]
        qid = q['source_id'] + '-' + version
        c.execute('INSERT INTO question_versions VALUES(?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET active=1',
                  (qid, q['source_id'], version, q['status'], payload))
        c.execute('''
            INSERT INTO questions (
                id, source_id, question_type, stem, option_a, option_b, option_c, option_d, option_e,
                answer, explanation, difficulty, subject, year, term, number, unit, concept,
                grading, status, images, source, version, active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                question_type=excluded.question_type,
                stem=excluded.stem,
                option_a=excluded.option_a,
                option_b=excluded.option_b,
                option_c=excluded.option_c,
                option_d=excluded.option_d,
                option_e=excluded.option_e,
                answer=excluded.answer,
                explanation=excluded.explanation,
                difficulty=excluded.difficulty,
                subject=excluded.subject,
                year=excluded.year,
                term=excluded.term,
                number=excluded.number,
                unit=excluded.unit,
                concept=excluded.concept,
                grading=excluded.grading,
                status=excluded.status,
                images=excluded.images,
                source=excluded.source,
                version=excluded.version,
                active=1,
                updated_at=excluded.updated_at
        ''', (
            qid, q.get('source_id', ''), q.get('question_type', q.get('kind', '')),
            q.get('stem', q.get('body', '')),
            q.get('option_a'), q.get('option_b'), q.get('option_c'), q.get('option_d'), q.get('option_e'),
            q.get('answer', ''), q.get('explanation', ''), q.get('difficulty', ''),
            q.get('subject', ''), int(q.get('year', 0)), q.get('term', ''), str(q.get('number', '')),
            q.get('unit', ''), q.get('concept', ''), q.get('grading', 'auto'), q.get('status', 'ready'),
            json.dumps(q.get('images', []), ensure_ascii=False),
            json.dumps(q.get('source', ''), ensure_ascii=False) if isinstance(q.get('source'), (dict, list)) else str(q.get('source', '') or ''),
            version, now, now
        ))
        indexed_items.append((qid, q['status'], q))

    sync_units(c, catalog['questions'])
    sync_catalog_index(c, indexed_items)
