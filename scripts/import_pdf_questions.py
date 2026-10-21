"""Import reviewed PDF question boundaries, without certifying text or answers.

Private layouts are reviewed against original pages, not generated from the raw
navigation index (which can contain answer rows or entire scanned pages).
Every record remains pending until the normal content/answer review passes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_layouts(private):
    path = private / 'term-pdf-layouts.json'
    return json.loads(path.read_text())['papers'] if path.exists() else []


def extract_records(paper, layout, private, rendered):
    if layout['source_filename'] != paper['source_filename'] or layout['source_sha256'] != paper['source_sha256']:
        raise ValueError('PDF layout source mismatch')
    if layout.get('review_status') != 'boundaries_verified' or not layout.get('questions'):
        raise ValueError('PDF question boundaries must be reviewed')
    pdf = private / paper['assets'][0]['path']
    if digest(pdf) != layout['source_sha256']:
        raise ValueError('PDF source hash mismatch')
    records = []
    seen = set()
    rendered.mkdir(parents=True, exist_ok=True)
    with fitz.open(pdf) as doc:
        for item in layout['questions']:
            key = item['key']
            if key in seen:
                raise ValueError('Duplicate PDF question key')
            seen.add(key)
            if item['kind'] not in ('single', 'multiple', 'written') or not item.get('regions'):
                raise ValueError('Invalid PDF question kind/regions')
            texts, images = [], []
            for region in item['regions']:
                page_no, box = region['page'], region['rect']
                if not 1 <= page_no <= len(doc) or len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
                    raise ValueError('Invalid PDF question region')
                if page_no not in layout['question_pages']:
                    raise ValueError('PDF question region is on an answer-only page')
                page = doc[page_no - 1]
                rect = fitz.Rect(box[0]*page.rect.width, box[1]*page.rect.height,
                                 box[2]*page.rect.width, box[3]*page.rect.height)
                texts.append(page.get_text(clip=rect).strip())
                identity = json.dumps([layout['source_sha256'], page_no, box], sort_keys=True)
                name = 'term-pdf-' + hashlib.sha256(identity.encode()).hexdigest()[:24] + '.png'
                path = rendered / name
                if not path.exists():
                    page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=rect).save(path)
                images.append(name)
            body = item.get('source_text') or '\n\n'.join(t for t in texts if t) or f"原卷第 {item['number']} 題，掃描文字尚待轉錄；請閱讀原卷。"
            sid = f"{paper['id']}-pdf-{key}"
            kind = item['kind']
            record = {
                'source_id': sid, 'subject': paper['subject'], 'year': paper['year'],
                'semester': paper['semester'], 'exam': paper['exam'], 'number': item['number'],
                'term': f"高二{'上' if paper['semester'] == 1 else '下'}第{paper['exam']}次段考",
                'kind': kind, 'question_type': {'single':'單選題', 'multiple':'多選題', 'written':'非選題'}[kind],
                'concept': '綜合能力', 'body': body, 'stem': body,
                'options': item.get('options', []), 'correct': [], 'answer': '', 'explanation': '',
                'difficulty': '', 'grading': 'record' if kind != 'written' else 'self',
                'images': images, 'answer_images': [], 'page': item['regions'][0]['page'],
                'source': paper['source_filename'], 'source_sha256': paper['source_sha256'],
                'source_regions': item['regions'], 'content_origin': 'original',
                'text_origin': 'reviewed_pdf_boundaries', 'text_status': 'pending_transcription',
                'transcription_method': item.get('transcription_method', 'pdf_text_unreviewed'),
                'status': 'disputed', 'issue': 'PDF 題號及範圍已核對；題幹、選項與答案尚待逐題校對',
                'import_method': 'reviewed_pdf_layout',
            }
            records.append(record)
    return records


def merge_records(catalog, records):
    result = copy.deepcopy(catalog)
    existing = {q['source_id']: q for q in result['questions']}
    for record in records:
        old = existing.get(record['source_id'])
        if old:
            if old.get('source_sha256') != record['source_sha256'] or old.get('source_regions') != record['source_regions']:
                raise ValueError('Imported PDF question source changed; review required')
            continue  # Preserve subsequent text/answer reviews and stable versions.
        result['questions'].append(record)
        existing[record['source_id']] = record
    return result


def source_index(records):
    return [{'id':q['source_id'], 'source_id':q['source_id'], 'number':q['number'],
             'section':q['question_type'], 'stem':q['body'], 'answer':'', 'explanation':'',
             'question_type':q['question_type'], 'page_hint':q['page'],
             'content_status':'source_reference', 'flags':[q['issue']]} for q in records]


def coverage_report(catalog, papers, layouts, db_ids=None):
    questions = catalog['questions']
    ids = [q['source_id'] for q in questions]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate catalog source IDs')
    sources = {q.get('source') for q in questions}
    expected_rows = {f"{p['id']}-pdf-{q['key']}": (p['source_sha256'], q['regions']) for p in papers
                     for layout in layouts if layout['source_filename'] == p['source_filename']
                     for q in layout['questions']}
    expected = set(expected_rows)
    stale = sorted(q['source_id'] for q in questions if q['source_id'] in expected_rows
                   and (q.get('source_sha256'), q.get('source_regions')) != expected_rows[q['source_id']])
    unmapped = sorted(q['source_id'] for q in questions
                      if q.get('import_method') == 'reviewed_pdf_layout' and q['source_id'] not in expected)
    missing_papers = sorted(p['source_filename'] for p in papers if p['source_filename'] not in sources)
    missing_questions = sorted(expected - set(ids))
    absent_db = sorted(set(ids) - db_ids) if db_ids is not None else []
    return {'passed': not (missing_papers or missing_questions or absent_db or stale or unmapped),
            'source_papers': len(papers), 'covered_papers': len(papers)-len(missing_papers),
            'reviewed_pdf_papers': len(layouts), 'reviewed_pdf_questions': len(expected),
            'catalog_questions': len(ids), 'missing_papers': missing_papers,
            'missing_pdf_questions': missing_questions, 'missing_database_questions': absent_db,
            'stale_pdf_questions': stale, 'unmapped_pdf_questions': unmapped,
            'content_review_complete': False}


def run(catalog_path, private, rendered, report_path, check=False, db_path=None, source=None):
    from scripts.file_publication import recover_publication
    journal=private/'term-publication-journal.json'
    if check and journal.exists():raise ValueError('Unfinished term publication; recovery is required before auditing')
    if not check:recover_publication(journal)
    inputs={path:path.read_bytes() if path.exists() else None for path in
            (catalog_path,private/'term.json',private/'term-pdf-layouts.json',private/'exam-materials-report.json',private/'material-inventory.json')}
    catalog = json.loads(inputs[catalog_path])
    papers = json.loads(inputs[private/'term.json'])
    raw_layouts=inputs[private/'term-pdf-layouts.json']
    layouts = json.loads(raw_layouts)['papers'] if raw_layouts else []
    for paper in papers:
        path=private/paper['question_index']
        inputs[path]=path.read_bytes() if path.exists() else None
    by_source = {p['source_filename']: p for p in papers}
    if len({p['source_filename'] for p in layouts}) != len(layouts):
        raise ValueError('Duplicate PDF layouts')
    if not check:
        for layout in layouts:
            paper = by_source[layout['source_filename']]
            records = extract_records(paper, layout, private, rendered)
            catalog = merge_records(catalog, records)
            if not any(p.get('source') == paper['source_filename'] for p in catalog['papers']):
                catalog['papers'].append({'paper':paper['id'], 'source':paper['source_filename'],
                                          'questions':len(records), 'import_method':'reviewed_pdf_layout'})
    db_ids = None
    if db_path:
        import sqlite3
        with sqlite3.connect(f'file:{db_path.resolve()}?mode=ro', uri=True) as conn:
            db_ids = {row[0] for row in conn.execute('SELECT source_id FROM question_versions WHERE active=1')}
    report = coverage_report(catalog, papers, layouts, db_ids)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if source is not None:
        from scripts.normalize_question_structure import source_id, MD_SUBJECTS
        base = source / '高二歷屆md版'
        originals = {p.name for p in (base/'原始PDF').glob('*.pdf') if '高二' in p.name}
        report['missing_library_papers'] = sorted(originals - set(by_source))
        markdown_ids = {source_id(MD_SUBJECTS[p.parent.parent.parent.name], p, p.read_text())
                        for p in base.glob('*/*段考*/*學年度/*.md') if '_第' in p.stem}
        report['markdown_questions'] = len(markdown_ids)
        report['missing_markdown_questions'] = sorted(markdown_ids - {q['source_id'] for q in catalog['questions']})
        report['passed'] = report['passed'] and bool(originals) and not (report['missing_library_papers'] or report['missing_markdown_questions'])
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if not report['passed']:
        raise ValueError('Incomplete term import; see '+str(report_path))
    if not check:
        from scripts.file_publication import publish_files
        updates={catalog_path:json.dumps(catalog,ensure_ascii=False,indent=2).encode()}
        # Prepare and validate the entire index set before changing live files.
        for layout in layouts:
            paper = by_source[layout['source_filename']]
            records = [q for q in catalog['questions'] if q.get('import_method') == 'reviewed_pdf_layout' and q.get('source') == paper['source_filename']]
            index = source_index(records)
            updates[private / paper['question_index']]=json.dumps(index,ensure_ascii=False,indent=2).encode()
            paper['question_count'] = len(index)
        if inputs[private/'material-inventory.json'] is not None:
            from scripts.material_inventory import sync_papers,inventory as material_inventory
            papers=sync_papers(papers,catalog,{})
            updates[private/'material-inventory.json']=json.dumps(material_inventory(catalog,papers,rendered),ensure_ascii=False,indent=2).encode()
        updates[private/'term.json']=json.dumps(papers,ensure_ascii=False,indent=2).encode()
        inventory_report=private/'exam-materials-report.json'
        if inventory_report.exists():
            from scripts.material_inventory import refresh_exam_report
            inventory=refresh_exam_report(json.loads(inputs[inventory_report]),papers)
            inventory.setdefault('counts',{}).update(term_papers=len(papers),term_indexed_records=sum(p['question_count'] for p in papers),
                                                    term_pdf_reviewed_papers=len(layouts),term_pdf_reviewed_questions=report['reviewed_pdf_questions'])
            updates[inventory_report]=json.dumps(inventory,ensure_ascii=False,indent=2).encode()
        def validate():
            for path,expected in inputs.items():
                current=path.read_bytes() if path.exists() else None
                if current!=expected:raise ValueError('Term metadata changed during import; retry from current files')
        publish_files(updates,private/'term-publication-journal.json',validate=validate)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, default=ROOT/'data/catalog.json')
    parser.add_argument('--private', type=Path, default=ROOT/'data/private')
    parser.add_argument('--rendered', type=Path, default=ROOT/'data/rendered')
    parser.add_argument('--report', type=Path, default=ROOT/'data/private/term-import-coverage.json')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--db', type=Path)
    parser.add_argument('--source', type=Path, default=Path('/home/ubuntu/study-source'))
    args = parser.parse_args()
    print(json.dumps(run(args.catalog, args.private, args.rendered, args.report, args.check, args.db, args.source), ensure_ascii=False))


if __name__ == '__main__':
    main()
