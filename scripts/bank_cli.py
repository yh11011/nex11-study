#!/usr/bin/env python3
"""Unified Question Bank CLI for inspecting sources, validating Canonical Paper
Packages, performing atomic single-paper upserts, and auditing the bank.

Usage examples:
  .venv/bin/python scripts/bank_cli.py inspect-source path/to/exam.pdf
  .venv/bin/python scripts/bank_cli.py validate-paper data/private/staging/paper.json
  .venv/bin/python scripts/bank_cli.py upsert-paper data/private/staging/paper.json
  .venv/bin/python scripts/bank_cli.py list-papers --track gsat
  .venv/bin/python scripts/bank_cli.py audit-db
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fitz
from question_bank import (
    infer_sub_subject_and_tags,
    init_bank_schema,
    upsert_paper_package,
    validate_paper_package,
)
from scripts.pdf_digitizer import parse_apcs_concept_pdf


def cmd_inspect_source(args: argparse.Namespace) -> int:
    path: Path = args.source.resolve()
    if not path.is_file():
        print(json.dumps({'error': f'File not found: {path}'}, ensure_ascii=False), file=sys.stderr)
        return 1

    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    suffix = path.suffix.lower()
    report: dict[str, Any] = {
        'filename': path.name,
        'sha256': sha,
        'size_bytes': path.stat().st_size,
        'format': suffix.lstrip('.'),
    }

    if suffix == '.pdf':
        doc = fitz.open(path)
        pua_count = 0
        raster_figs = 0
        drawing_pages = 0
        total_chars = 0
        right_col_blocks = 0
        for page in doc:
            pw, ph = page.rect.width, page.rect.height
            txt = page.get_text()
            total_chars += len(txt.strip())
            pua_count += sum(1 for ch in txt if '\ue000' <= ch <= '\uf8ff')
            for im in page.get_images():
                for r in page.get_image_rects(im[0]):
                    if 32 <= r.width <= pw * 0.92 and 22 <= r.height <= ph * 0.80:
                        raster_figs += 1
            if len(page.get_drawings()) >= 8:
                drawing_pages += 1
            for b in page.get_text('blocks'):
                if b[6] == 0 and b[0] >= 265 and b[4].strip():
                    right_col_blocks += 1
        report.update(
            pages=len(doc),
            total_text_chars=total_chars,
            is_scanned_only=total_chars < len(doc) * 30,
            pua_symbol_chars=pua_count,
            embedded_figure_rects=raster_figs,
            vector_drawing_pages=drawing_pages,
            two_column_blocks=right_col_blocks,
            recommended_pipeline=(
                'ocr_or_layout_required' if total_chars < len(doc) * 30
                else ('apcs_two_column_code' if right_col_blocks >= len(doc) * 2 else 'pdf_math_and_pure_figure')
            ),
        )
        doc.close()
    else:
        text = path.read_text(encoding='utf-8', errors='replace')
        report.update(lines=len(text.splitlines()), chars=len(text))

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_extract_apcs_paper(args: argparse.Namespace) -> int:
    pdf_path = args.pdf.resolve()
    sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    parsed = parse_apcs_concept_pdf(pdf_path, args.exam, args.lang)
    year = int(args.exam.split('-')[0]) if args.exam[:4].isdigit() else 2025
    slug = args.exam.lower().replace('範例', 'sample')
    pid = f'apcs-concept-{slug}'

    questions = []
    for item in parsed:
        qnum = item['number']
        sid = f"apcs-{args.exam}-concept-{qnum:02d}"
        topic = '程式識讀與演算法'
        for words, label in [
            (['遞迴', '遞回'], '遞迴與函式'),
            (['二分', '搜尋', '排序'], '排序與搜尋'),
            (['樹', '圖論', '最短路徑', '串列'], '資料結構與圖論'),
            (['字串', '字元', '陣列', '列表', '矩陣'], '陣列與字串'),
            (['迴圈', 'while', 'for '], '條件與迴圈'),
        ]:
            if any(w in item['stem'] for w in words):
                topic = label
                break
        questions.append({
            'source_id': sid,
            'paper_order': qnum,
            'slot_key': f'q-{qnum:02d}',
            'display_number': str(qnum),
            'section_title': f'程式設計觀念題（{args.lang}）',
            'question_type': '單選題',
            'interaction_kind': 'single',
            'stem': item['stem'],
            'choices': item['choices'],
            'correct': [item['correct']],
            'answer': item['correct'],
            'explanation': f'依官方題本標示標準答案為 ({item["correct"]})。',
            'concept': topic,
            'topic': topic,
            'grading': 'auto',
            'images': [],
            'inline_diagram': item.get('inline_diagram', False),
            'source': pdf_path.name,
            'source_sha256': sha,
            'apcs_exam': args.exam,
            'apcs_kind': 'concept',
            'language': args.lang,
            'status': 'ready',
        })

    pkg = {
        'paper': {
            'id': pid,
            'track': 'apcs',
            'title': f'APCS 觀念題（程式識讀）· {args.exam}',
            'subject': 'APCS',
            'year': year,
            'semester': 0,
            'exam_no': 0,
            'variant': args.exam,
            'language': args.lang,
            'visibility': args.visibility,
            'owner_user_id': args.owner,
            'source_filename': pdf_path.name,
            'source_sha256': sha,
        },
        'passages': [],
        'questions': questions,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding='utf-8')
    errs = validate_paper_package(pkg, rendered_dir=args.rendered)
    print(json.dumps({'paper_id': pid, 'questions': len(questions), 'validation_errors': errs}, ensure_ascii=False, indent=2))
    return 1 if errs else 0


def cmd_validate_paper(args: argparse.Namespace) -> int:
    pkg = json.loads(args.package.read_text(encoding='utf-8'))
    errs = validate_paper_package(pkg, rendered_dir=args.rendered)
    tag_summary: dict[str, int] = {}
    for q in pkg.get('questions', []):
        merged = {**q, 'subject': q.get('subject') or pkg.get('paper', {}).get('subject', '')}
        sub, tags = infer_sub_subject_and_tags(merged)
        if sub:
            tag_summary[f'子科:{sub}'] = tag_summary.get(f'子科:{sub}', 0) + 1
        for _, _, tname in tags:
            tag_summary[tname] = tag_summary.get(tname, 0) + 1

    out = {
        'valid': not errs,
        'paper_id': pkg.get('paper', {}).get('id'),
        'question_count': len(pkg.get('questions', [])),
        'figure_questions': sum(1 for q in pkg.get('questions', []) if q.get('images')),
        'auto_classified_tags': dict(sorted(tag_summary.items(), key=lambda kv: -kv[1])[:15]),
        'errors': errs,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if not errs else 1


def upsert_into_db_and_registry(
    packages: list[dict[str, Any]],
    db_path: Path,
    rendered_dir: Path,
    registry_path: Path | None = None,
    strict: bool = True,
) -> list[dict[str, Any]]:
    if strict:
        for pkg in packages:
            errs = validate_paper_package(pkg, rendered_dir=rendered_dir)
            if errs:
                raise ValueError(f"Package {pkg.get('paper', {}).get('id')} invalid: {errs[:5]}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.is_file():
        bdir = ROOT / 'data/private/backups'
        bdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')
        bpath = bdir / f'upsert-{stamp}.db'
        with sqlite3.connect(db_path) as src, sqlite3.connect(bpath) as dst:
            src.backup(dst)
        # Keep only latest 10 incremental backups to bound disk usage
        backups = sorted(bdir.glob('upsert-*.db'))
        for old_b in backups[:-10]:
            old_b.unlink(missing_ok=True)

    results = []
    user_tables = ('sessions', 'attempts', 'drafts', 'session_submissions', 'question_feedbacks')
    with sqlite3.connect(db_path, timeout=20) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        existing_tables = {
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        before = {
            t: conn.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]
            for t in user_tables if t in existing_tables
        }
        for pkg in packages:
            res = upsert_paper_package(conn, pkg, rendered_dir=rendered_dir, strict=strict)
            results.append(res)
        for t, cnt in before.items():
            after_cnt = conn.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]
            if after_cnt != cnt:
                raise RuntimeError(f'User table row count changed unexpectedly during upsert: {t}')
        conn.commit()

    if registry_path is not None:
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        reg: dict[str, Any] = {}
        if registry_path.is_file():
            reg = json.loads(registry_path.read_text(encoding='utf-8'))
        papers_map = reg.setdefault('papers', {})
        for pkg in packages:
            papers_map[pkg['paper']['id']] = pkg
        tmp = registry_path.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(registry_path)

    return results


def cmd_upsert_paper(args: argparse.Namespace) -> int:
    pkg = json.loads(args.package.read_text(encoding='utf-8'))
    registry = None if args.no_registry else args.registry
    res = upsert_into_db_and_registry([pkg], args.db, args.rendered, registry_path=registry, strict=not args.allow_disputed)
    print(json.dumps({'upserted': res[0]}, ensure_ascii=False, indent=2))
    return 0


def cmd_list_papers(args: argparse.Namespace) -> int:
    with sqlite3.connect(args.db) as conn:
        conn.row_factory = sqlite3.Row
        init_bank_schema(conn)
        sql = 'SELECT id, track, year, semester, exam_no, subject, variant, ready_count, question_count, visibility, title FROM exam_papers'
        params: list[Any] = []
        clauses = []
        if args.track:
            clauses.append('track=?')
            params.append(args.track)
        if args.subject:
            clauses.append('subject=?')
            params.append(args.subject)
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        sql += ' ORDER BY track, year DESC, semester, exam_no, subject'
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    print(json.dumps({'count': len(rows), 'papers': rows}, ensure_ascii=False, indent=2))
    return 0


def cmd_audit_db(args: argparse.Namespace) -> int:
    with sqlite3.connect(args.db) as conn:
        conn.row_factory = sqlite3.Row
        init_bank_schema(conn)
        by_track = [
            dict(r) for r in conn.execute(
                '''SELECT track,
                          count(DISTINCT paper_id) AS papers,
                          count(*) AS total_questions,
                          sum(CASE WHEN quality_status='ready' THEN 1 ELSE 0 END) AS ready_questions,
                          sum(CASE WHEN quality_status!='ready' THEN 1 ELSE 0 END) AS disputed_questions,
                          sum(has_figure) AS with_figures
                   FROM question_catalog
                   GROUP BY track ORDER BY track'''
            ).fetchall()
        ]
        fts_cnt = conn.execute('SELECT count(*) FROM question_fts').fetchone()[0]
        tags_cnt = conn.execute('SELECT count(*) FROM taxonomy_tags').fetchone()[0]
        links_cnt = conn.execute('SELECT count(*) FROM question_tag_links').fetchone()[0]
        full_ready_papers = conn.execute(
            'SELECT track, count(*) AS cnt FROM exam_papers WHERE ready_count = question_count AND question_count > 0 GROUP BY track'
        ).fetchall()

    report = {
        'database': str(args.db),
        'tracks': by_track,
        'full_ready_papers_by_track': {r['track']: r['cnt'] for r in full_ready_papers},
        'fts_indexed_questions': fts_cnt,
        'taxonomy_tags': tags_cnt,
        'question_tag_links': links_cnt,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)

    s_insp = sub.add_parser('inspect-source', help='Inspect a raw PDF/MD/HTML exam file before extraction')
    s_insp.add_argument('source', type=Path)
    s_insp.set_defaults(func=cmd_inspect_source)

    s_apcs = sub.add_parser('extract-apcs-paper', help='Digitize an APCS concept PDF into a Canonical Paper Package')
    s_apcs.add_argument('--pdf', type=Path, required=True)
    s_apcs.add_argument('--exam', required=True)
    s_apcs.add_argument('--lang', default='C')
    s_apcs.add_argument('--owner', default='1')
    s_apcs.add_argument('--visibility', default='owner', choices=('public', 'owner'))
    s_apcs.add_argument('--rendered', type=Path, default=ROOT / 'data/rendered')
    s_apcs.add_argument('-o', '--output', type=Path, required=True)
    s_apcs.set_defaults(func=cmd_extract_apcs_paper)

    s_val = sub.add_parser('validate-paper', help='Run quality & digitization gates on a Canonical Paper Package')
    s_val.add_argument('package', type=Path)
    s_val.add_argument('--rendered', type=Path, default=ROOT / 'data/rendered')
    s_val.set_defaults(func=cmd_validate_paper)

    s_ups = sub.add_parser('upsert-paper', help='Atomically insert/update a single paper into study.db')
    s_ups.add_argument('package', type=Path)
    s_ups.add_argument('--db', type=Path, default=ROOT / 'data/study.db')
    s_ups.add_argument('--rendered', type=Path, default=ROOT / 'data/rendered')
    s_ups.add_argument('--registry', type=Path, default=ROOT / 'data/private/published-papers.json')
    s_ups.add_argument('--no-registry', action='store_true')
    s_ups.add_argument('--allow-disputed', action='store_true')
    s_ups.set_defaults(func=cmd_upsert_paper)

    s_list = sub.add_parser('list-papers', help='List indexed exam papers in study.db')
    s_list.add_argument('--track', choices=('term', 'gsat', 'apcs', 'motorcycle'))
    s_list.add_argument('--subject', default='')
    s_list.add_argument('--db', type=Path, default=ROOT / 'data/study.db')
    s_list.set_defaults(func=cmd_list_papers)

    s_aud = sub.add_parser('audit-db', help='Summarize question bank counts, tags, FTS, and paper readiness')
    s_aud.add_argument('--db', type=Path, default=ROOT / 'data/study.db')
    s_aud.set_defaults(func=cmd_audit_db)

    args = p.parse_args()
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
