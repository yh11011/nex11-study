"""Publish a validated motorcycle-only addition without replacing user records.

Run from the official checkout after tests and build:
  python -m scripts.publish_motorcycle --candidate data/private/motorcycle/catalog.candidate.json
Uses the existing service stop/start and recoverable publication protocol.
"""
import argparse
import datetime
import json
import sqlite3
from pathlib import Path

from scripts.catalog_store import import_catalog_into
from scripts.file_publication import publish_files
from scripts.question_quality import quality_problem
from scripts.audit_question_db import audit_question, audit_connection
from scripts.rebuild_questions import stopped_service

ROOT=Path(__file__).resolve().parents[1]


def validate_change(old, new):
    normal=lambda data:[q for q in data['questions'] if q['subject']!='機車筆試']
    if normal(old)!=normal(new):raise ValueError('Candidate changes non-motorcycle questions')
    if {k:v for k,v in old.items() if k!='questions'} != {k:v for k,v in new.items() if k!='questions'}:
        raise ValueError('Candidate changes unrelated catalog metadata')
    old_ids={q['source_id'] for q in old['questions']}
    ids=[q['source_id'] for q in new['questions']]
    if len(ids)!=len(set(ids)) or not old_ids<=set(ids):raise ValueError('Candidate loses or duplicates source IDs')
    bank=[q for q in new['questions'] if q['subject']=='機車筆試']
    if len(bank)<100:raise ValueError('Need at least 100 motorcycle questions')
    for q in bank:
        errors=audit_question(q)
        problem=quality_problem(q,True)
        if errors or problem:raise ValueError(f"{q['source_id']}: {errors} {problem}")
    return len(bank)


def publish(candidate, root=ROOT):
    catalog=root/'data/catalog.json';db=root/'data/study.db'
    baseline=catalog.read_bytes();new=json.loads(candidate.read_text())
    count=validate_change(json.loads(baseline),new)
    journal=root/'data/private/term-publication-journal.json'
    if journal.exists():raise ValueError('Recover unfinished publication before continuing')
    backup=root/'data/private/motorcycle'/('before-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.db')
    backup.parent.mkdir(parents=True,exist_ok=True)
    with stopped_service(root):
        if catalog.read_bytes()!=baseline:raise ValueError('Catalog changed during validation')
        with sqlite3.connect(db) as live,sqlite3.connect(backup) as saved:live.backup(saved)
        def finalize():
            with sqlite3.connect(db) as c:
                c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('BEGIN IMMEDIATE')
                tables=['sessions','attempts','drafts','session_submissions','question_feedbacks']
                before={t:[tuple(r) for r in c.execute('SELECT * FROM '+t+' ORDER BY rowid')] for t in tables}
                import_catalog_into(c,new)
                audit=audit_connection(c,db)
                if not audit['passed']:raise ValueError('Published question audit failed')
                for table in tables:
                    if before[table]!=[tuple(r) for r in c.execute('SELECT * FROM '+table+' ORDER BY rowid')]:
                        raise ValueError('User records changed: '+table)
                actual=c.execute("SELECT count(*) FROM questions WHERE active=1 AND status='ready' AND subject='機車筆試'").fetchone()[0]
                if actual!=count:raise ValueError('Motorcycle ready count mismatch')
        def unchanged():
            if catalog.read_bytes()!=baseline:raise ValueError('Catalog changed before publication')
        publish_files({catalog:json.dumps(new,ensure_ascii=False,indent=2).encode()},journal,finalize=finalize,validate=unchanged)
    return {'motorcycle_questions':count,'backup':str(backup)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--candidate',type=Path,required=True)
    args=p.parse_args();print(json.dumps(publish(args.candidate),ensure_ascii=False))
