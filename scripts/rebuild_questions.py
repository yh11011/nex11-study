#!/usr/bin/env python3
"""Build privately, validate, then publish without replacing the live database.

Only generated catalog/index/report files are published. Immutable images are
installed first. A durable metadata journal remains until the database import
and history checks have committed; startup recovery reimports the old catalog.
"""
import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0, str(ROOT))
from scripts.audit_question_db import audit_connection, audit_db
from scripts.catalog_store import import_catalog_into
from scripts.file_publication import publish_files, recover_publication

INPUTS = ('term.json', 'term-pdf-layouts.json', 'question-reviews.json',
          'answer-evidence.json', 'exam-materials-report.json', 'exam-paper-evidence.json', 'gsat.json')
REPORTS = ('import-report.json', 'IMPORT_REPORT.md', 'ALL_SUBJECTS_REPORT.md',
           'questions_structured.json', 'QUESTION_DB_AUDIT.json', 'QUESTION_DB_AUDIT.md')
PRIVATE_REPORTS = ('term-import-coverage.json', 'question-review-report.json',
                   'question-materials-report.json', 'material-inventory.json')


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def code_digest(root):
    paths = list(root.glob('*.py')) + list((root/'scripts').glob('*.py')) + list((root/'scripts').glob('*.sh'))
    return hashlib.sha256(json.dumps([(str(p.relative_to(root)), digest(p)) for p in sorted(paths)]).encode()).hexdigest()


def source_digest(source):
    directory=source/'高二歷屆md版'
    paths=sorted(p for p in directory.rglob('*') if p.is_file() and p.suffix.lower() in ('.md','.pdf'))
    if not paths:raise ValueError('No source exam documents')
    return hashlib.sha256(json.dumps([(str(p.relative_to(source)),digest(p)) for p in paths]).encode()).hexdigest()


def contained(root, relative):
    path=root/relative
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError('Unsafe candidate path: '+str(relative))
    return path


def metadata_paths(root):
    private=root/'data/private'
    paths=[root/'data/catalog.json']
    paths.extend(private/name for name in INPUTS if (private/name).exists())
    for item in json.loads((private/'term.json').read_text()):
        paths.append(contained(private,item['question_index']))
    return sorted(set(paths))


def file_snapshot(root):
    return {str(p.relative_to(root)):digest(p) for p in metadata_paths(root)}


def prepare(root, source, stage, reviews=None, paper_evidence=None):
    if stage.exists():raise ValueError('Candidate directory already exists')
    if (root/'data/private/term-publication-journal.json').exists():
        raise ValueError('Recover the unfinished publication before rebuilding')
    baseline=file_snapshot(root);code=code_digest(root);sources=source_digest(source)
    stage.mkdir(parents=True,mode=0o700)
    for path in root.glob('*.py'):shutil.copy2(path,stage/path.name)
    shutil.copytree(root/'scripts',stage/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
    private=stage/'data/private';private.mkdir(parents=True)
    live=root/'data/private'
    for relative in baseline:
        if relative=='data/catalog.json':continue
        target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(root/relative,target)
    if reviews is not None:
        shutil.copy2(reviews,private/'question-reviews.json')
    if paper_evidence is not None:
        shutil.copy2(paper_evidence,private/'exam-paper-evidence.json')
    # Source PDFs are immutable inputs. No source repository scripts are run.
    for item in json.loads((live/'term.json').read_text()):
        for asset in item['assets']:
            src=contained(live,asset['path']);dest=contained(private,asset['path'])
            if digest(src)!=asset['sha256']:raise ValueError('Source PDF checksum mismatch')
            if not dest.exists():
                dest.parent.mkdir(parents=True,exist_ok=True);os.link(src,dest)
    from scripts.import_motorcycle import preserve_for_rebuild
    preserve_for_rebuild(root, stage)
    manifest={'baseline':baseline,'code_sha256':code,'source_sha256':sources,'source':str(source),
              'created':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (stage/'build-inputs.json').write_text(json.dumps(manifest,indent=2))
    return manifest


def candidate_env(stage):
    env=os.environ.copy()
    # Never inherit a production DB/catalog/library override into a candidate.
    for name in ('STUDY_DB','STUDY_CATALOG','STUDY_RENDERED','STUDY_LIBRARY_DIR','PYTHONPATH'):
        env.pop(name,None)
    env.update(STUDY_RENDERED=str(stage/'data/rendered'),STUDY_DB=str(stage/'data/study.db'),
               STUDY_CATALOG=str(stage/'data/catalog.json'),STUDY_LIBRARY_DIR=str(stage/'data/private'))
    return env


def generated_files(stage):
    data=stage/'data';private=data/'private'
    paths=[data/'catalog.json',private/'term.json',private/'exam-materials-report.json']
    paths.extend(private/name for name in INPUTS if (private/name).is_file())
    paths.extend(data/name for name in REPORTS if (data/name).is_file())
    paths.extend(private/name for name in PRIVATE_REPORTS if (private/name).is_file())
    for item in json.loads((private/'term.json').read_text()):paths.append(contained(private,item['question_index']))
    paths.extend((data/'rendered').glob('*.png'))
    return sorted(set(paths))


def seal(root,source,stage):
    inputs=json.loads((stage/'build-inputs.json').read_text())
    if inputs['baseline']!=file_snapshot(root):raise ValueError('Live metadata changed during build')
    if inputs['code_sha256']!=code_digest(root):raise ValueError('Code changed during build')
    if inputs['source_sha256']!=source_digest(source):raise ValueError('Source documents changed during build')
    report=json.loads((stage/'data/QUESTION_DB_AUDIT.json').read_text())
    if not report['passed'] or not report['active_questions']:raise ValueError('Candidate audit failed')
    coverage=json.loads((stage/'data/private/term-import-coverage.json').read_text())
    if not coverage['passed']:raise ValueError('Candidate coverage failed')
    from scripts.material_inventory import validate_inventory
    validate_inventory(json.loads((stage/'data/catalog.json').read_text()),
                       json.loads((stage/'data/private/term.json').read_text()),
                       json.loads((stage/'data/private/material-inventory.json').read_text()),
                       stage/'data/rendered',report)
    with sqlite3.connect(stage/'data/study.db') as c:
        ready={r[0] for r in c.execute("select source_id from question_versions where active=1 and status='ready'")}
    live=json.loads((root/'data/catalog.json').read_text())
    all_ids={q['source_id'] for q in json.loads((stage/'data/catalog.json').read_text())['questions']}
    if not {q['source_id'] for q in live['questions']}<=all_ids:raise ValueError('Rebuild lost source IDs')
    # A raw rebuild must not silently regress already served questions.
    if (root/'data/study.db').exists():
        with sqlite3.connect(f'file:{root}/data/study.db?mode=ro',uri=True) as c:
            prior={r[0] for r in c.execute("select source_id from question_versions where active=1 and status='ready'")}
        from scripts.question_quality import quality_problem
        candidates=json.loads((stage/'data/catalog.json').read_text())['questions']
        originals={q['source_id']:q for q in live['questions']}
        replacements={q.get('original_source_id'):q['source_id'] for q in candidates
                      if q.get('content_origin')=='adapted' and q['source_id'] in ready
                      and q.get('original_source_id') in originals
                      and q.get('source_sha256')==originals[q['original_source_id']].get('source_sha256')
                      and not quality_problem(q,True)}
        lost=prior-ready-set(replacements)
        if lost:raise ValueError('Rebuild disabled ready questions: '+', '.join(sorted(lost)))
        inputs['reviewed_replacements']={sid:replacements[sid] for sid in sorted(prior-ready)}
    inputs['files']={str(p.relative_to(stage)):digest(p) for p in generated_files(stage)}
    inputs['audit']={k:report[k] for k in ('active_questions','ready_questions','failed_ready_questions','passed')}
    (stage/'validated.json').write_text(json.dumps(inputs,ensure_ascii=False,indent=2))
    return inputs


def verify_seal(root,stage):
    manifest=json.loads((stage/'validated.json').read_text())
    if manifest['baseline']!=file_snapshot(root):raise ValueError('Live metadata changed; rebuild candidate again')
    if manifest['code_sha256']!=code_digest(root):raise ValueError('Candidate code is stale')
    if manifest['source_sha256']!=source_digest(Path(manifest['source'])):raise ValueError('Candidate sources are stale')
    for relative,expected in manifest['files'].items():
        if digest(contained(stage,relative))!=expected:raise ValueError('Candidate artifact changed: '+relative)
    return manifest


def preserve_history(conn,backup):
    conn.execute('ATTACH DATABASE ? AS prior',(str(backup),))
    for name, in conn.execute("select name from prior.sqlite_master where type='table'").fetchall():
        # Curriculum links are regenerated catalog metadata, not user work.
        if name in ('questions','question_versions','curriculum_units','question_units','sqlite_sequence'):continue
        quoted='"'+name.replace('"','""')+'"'
        for first,second in (('main','prior'),('prior','main')):
            if conn.execute(f'SELECT * FROM {first}.{quoted} EXCEPT SELECT * FROM {second}.{quoted} LIMIT 1').fetchone():
                raise ValueError('User data changed: '+name)
    columns='id,source_id,version,status,content'
    if conn.execute(f'SELECT {columns} FROM prior.question_versions EXCEPT SELECT {columns} FROM main.question_versions LIMIT 1').fetchone():
        raise ValueError('Historical question versions changed')


@contextlib.contextmanager
def stopped_service(root):
    result=subprocess.run(['systemctl','show','study.service','-p','WorkingDirectory','--value'],capture_output=True,text=True)
    managed=result.returncode==0 and result.stdout.strip()==str(root)
    active=managed and subprocess.run(['systemctl','is-active','--quiet','study.service']).returncode==0
    if active:subprocess.run(['sudo','-n','systemctl','stop','study.service'],check=True)
    try:yield
    finally:
        if active:subprocess.run(['sudo','-n','systemctl','start','study.service'],check=True)


def publish(root,stage,db_path):
    manifest=verify_seal(root,stage)
    updates={};assets=[]
    for relative in manifest['files']:
        src=contained(stage,relative);dest=contained(root,relative)
        if relative.startswith('data/rendered/'):
            if dest.exists() and digest(dest)!=digest(src):raise ValueError('Immutable asset collision: '+relative)
            if not dest.exists():assets.append((src,dest))
        elif not dest.exists() or digest(dest)!=digest(src):updates[dest]=src.read_bytes()
    # Install immutable assets before switching any metadata. Old sessions retain
    # their original assets; unreferenced new files are harmless after rollback.
    for src,dest in assets:
        dest.parent.mkdir(parents=True,exist_ok=True)
        temporary=dest.with_suffix('.installing');shutil.copy2(src,temporary);os.replace(temporary,dest)
    journal=root/'data/private/term-publication-journal.json'
    backup=root/'data/private/rebuild-backups'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ.db')
    backup.parent.mkdir(parents=True,exist_ok=True)
    # The live DB is never replaced with the candidate DB: it may contain newer
    # user work. Only catalog versioning runs on its latest state, under a write
    # transaction, with metadata recovery retained through the final audit.
    with stopped_service(root):
        verify_seal(root,stage)
        with sqlite3.connect(db_path) as live,sqlite3.connect(backup) as saved:live.backup(saved)
        def finalize():
            with sqlite3.connect(db_path) as c:
                c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('BEGIN IMMEDIATE')
                import_catalog_into(c,json.loads((root/'data/catalog.json').read_text()))
                report=audit_connection(c,db_path)
                for key,expected in manifest['audit'].items():
                    if report[key]!=expected:raise ValueError('Published audit mismatch: '+key)
                preserve_history(c,backup)
        try:publish_files(updates,journal,finalize=finalize,validate=lambda:verify_seal(root,stage))
        except Exception:
            # File publication has restored the previous catalog. Reconcile any
            # completed catalog transaction without restoring stale user tables.
            recover_publication(journal)
            with sqlite3.connect(db_path) as c:import_catalog_into(c,json.loads((root/'data/catalog.json').read_text()))
            raise
    result={'published':True,'candidate':str(stage),'backup':str(backup),'audit':manifest['audit']}
    (root/'data/private/rebuild-publication.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=Path('/home/ubuntu/study-source'))
    p.add_argument('--db',type=Path,default=ROOT/'data/study.db')
    p.add_argument('--candidate-only',action='store_true')
    p.add_argument('--output',type=Path)
    p.add_argument('--reviews',type=Path,help='Use and publish a complete candidate private review ledger')
    p.add_argument('--paper-evidence',type=Path,help='Use and publish source-bound paper answer evidence')
    p.add_argument('--publish',type=Path,help='Publish a previously validated candidate')
    args=p.parse_args();source=args.source.resolve();db=args.db.resolve()
    if args.publish and (args.reviews or args.paper_evidence):p.error('Evidence overrides are only used when building a new candidate')
    if ROOT==Path('/home/ubuntu/nex11/study') and db!=ROOT/'data/study.db' and not args.candidate_only:
        p.error('Production publication must update its configured live database')
    lock=ROOT/'data/private/rebuild.lock';lock.parent.mkdir(parents=True,exist_ok=True)
    with lock.open('a') as stream:
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.publish:result=publish(ROOT,args.publish.resolve(),db)
        else:
            stage=(args.output or ROOT/'data/private/rebuild-candidates'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')).resolve()
            if stage==ROOT or ROOT.is_relative_to(stage):p.error('Candidate must be a separate directory')
            prepare(ROOT,source,stage,args.reviews.resolve() if args.reviews else None,
                    args.paper_evidence.resolve() if args.paper_evidence else None)
            env=candidate_env(stage)
            with (stage/'build.log').open('w') as log:
                subprocess.run(['bash','scripts/build_question_candidate.sh',str(source),sys.executable],cwd=stage,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
            old_rendered=os.environ.get('STUDY_RENDERED');os.environ['STUDY_RENDERED']=str(stage/'data/rendered')
            try:manifest=seal(ROOT,source,stage)
            finally:
                if old_rendered is None:os.environ.pop('STUDY_RENDERED',None)
                else:os.environ['STUDY_RENDERED']=old_rendered
            result={'candidate':str(stage),'audit':manifest['audit'],'published':False}
            if not args.candidate_only:result=publish(ROOT,stage,db)
        print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
