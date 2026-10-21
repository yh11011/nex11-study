"""Compile private corrections into a versionable catalog, without touching SQLite.

Usage: python -m scripts.apply_question_reviews --catalog <snapshot> \
  --reviews <private repairs.json> --output <candidate.json> --report <report.json>
Unreviewed questions retain their existing availability unless --require-reviewed
is explicitly supplied. Never equate the structural audit with content verification.
"""
import argparse
import copy
import json
from collections import Counter
from pathlib import Path
from scripts.audit_question_db import audit_question
from scripts.question_quality import fingerprint


def compile_reviews(catalog, reviews, require_reviewed=False):
    result = copy.deepcopy(catalog)
    questions, ledger = [], []
    originals = {q['source_id'] for q in catalog['questions']}
    if len(originals) != len(catalog['questions']):
        raise ValueError('Duplicate source IDs')
    if set(reviews) - originals:
        raise ValueError('Review references unknown source IDs')
    for original in catalog['questions']:
        sid = original['source_id']
        correction = reviews.get(sid)
        if not correction:
            q = copy.deepcopy(original)
            findings = audit_question(q)
            ledger.append({'source_id': sid, 'outcome': 'pending',
                           'findings': findings, 'reason': '尚未完成題幹與答案逐題校對'})
            if require_reviewed:
                q.update(status='disputed', issue='尚未完成題幹與答案逐題校對',
                         quality_review={'status': 'pending'})
            questions.append(q)
            continue
        q, evidence = copy.deepcopy(correction['question']), correction['evidence']
        if evidence.get('source_sha256') != original.get('source_sha256'):
            raise ValueError(f'{sid}: source changed since review')
        if not evidence.get('content') or not evidence.get('answer'):
            raise ValueError(f'{sid}: missing content/answer evidence')
        if not evidence.get('pages') and q.get('content_origin') != 'authored':
            raise ValueError(f'{sid}: missing source pages')
        adapted = q.get('content_origin') == 'adapted'
        if adapted:
            if q.get('original_source_id') != sid or q['source_id'] == sid:
                raise ValueError(f'{sid}: adaptations require a separate source ID')
            retired = copy.deepcopy(original)
            retired.update(status='disputed', issue='已建立純文字改編版本；原版保留供歷史紀錄查閱')
            questions.append(retired)
        elif q['source_id'] != sid:
            raise ValueError(f'{sid}: unexpected source ID change')
        if q.get('answer_images'):
            raise ValueError(f'{sid}: answer images are not permitted')
        if q.get('images'):
            from scripts.visual_materials import visual_problem
            finding=visual_problem(q)
            if finding:raise ValueError(f'{sid}: {finding}')
        problems = audit_question(q)
        if problems:
            raise ValueError(f'{sid}: {problems}')
        q.update(status='ready', issue='', quality_review={
            'status': 'verified', 'fingerprint': fingerprint(q)})
        questions.append(q)
        ledger.append({'source_id': sid, 'result_source_id': q['source_id'],
                       'outcome': 'adapted' if adapted else 'verified',
                       'fingerprint': fingerprint(q), 'evidence': evidence})
    ids = [q['source_id'] for q in questions]
    if len(ids) != len(set(ids)):
        raise ValueError('Result contains duplicate source IDs')
    result['questions'] = questions
    result['require_quality_review'] = require_reviewed
    return result, {'counts': dict(Counter(row['outcome'] for row in ledger)), 'questions': ledger}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ('catalog', 'reviews', 'output', 'report'):
        p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--require-reviewed', action='store_true')
    args = p.parse_args()
    if args.output.resolve() == args.catalog.resolve():
        p.error('Output must differ from the immutable input snapshot')
    result, report = compile_reviews(json.loads(args.catalog.read_text()),
                                    json.loads(args.reviews.read_text()), args.require_reviewed)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report['counts']))


if __name__ == '__main__':
    main()
