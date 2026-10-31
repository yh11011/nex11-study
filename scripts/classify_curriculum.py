#!/usr/bin/env python3
"""Audit all active academic questions and optionally publish only unit links.

Does not import/rebuild the catalog or change questions, sessions, or attempts.
Evidence and pending source IDs are private runtime data, never Git artifacts.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from curriculum_units import SUBJECTS, UNITS, classify, sync_units


def report_for(questions):
    subjects = defaultdict(lambda: dict(total=0, classified=0, pending=0, multi_unit=0))
    pending = []
    evidence = []
    counts = Counter()
    for q in questions:
        if q.get('subject') not in SUBJECTS:
            continue
        hits = classify(q)
        stats = subjects[q['subject']]
        stats['total'] += 1
        stats['classified' if hits else 'pending'] += 1
        stats['multi_unit'] += len(hits) > 1
        if not hits:
            pending.append(dict(source_id=q['source_id'], subject=q['subject']))
        for unit_id, match in hits:
            counts[unit_id] += 1
            evidence.append(dict(source_id=q['source_id'], unit_id=unit_id, match=match))
    return dict(subjects=dict(subjects), units=[dict(id=u['id'], subject=u['subject'], name=u['name'],
                questions=counts[u['id']]) for u in UNITS if counts[u['id']]], pending=pending, evidence=evidence)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=Path, default=ROOT/'data/study.db')
    p.add_argument('--report', type=Path, default=ROOT/'data/private/unit-classification-report.json')
    p.add_argument('--apply', action='store_true', help='Back up SQLite and update only classification tables')
    args = p.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + '?mode=ro', uri=True) as c:
        questions = [json.loads(r[0]) for r in c.execute('SELECT content FROM question_versions WHERE active=1 ORDER BY rowid')]
    report = report_for(questions)
    if args.apply:
        backup = args.db.parent/'private/unit-backups'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ.db')
        backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with sqlite3.connect(args.db) as c, sqlite3.connect(backup) as saved:
            c.backup(saved)
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('BEGIN IMMEDIATE')
            # Re-read inside the transaction in case a catalog import just ran.
            questions = [json.loads(r[0]) for r in c.execute('SELECT content FROM question_versions WHERE active=1 ORDER BY rowid')]
            sync_units(c, questions)
            report = report_for(questions)
        backup.chmod(0o600)
        report['backup'] = str(backup)
    args.report.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    args.report.touch(mode=0o600, exist_ok=True)
    args.report.chmod(0o600)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(dict(applied=args.apply, subjects=report['subjects'], units=len(report['units']),
                          report=str(args.report)), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
