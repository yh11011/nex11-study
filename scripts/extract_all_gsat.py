#!/usr/bin/env python3
"""Extract GSAT material with source references; never activate unreviewed questions.

PDFs remain canonical for formulas, diagrams and scoring tables. Extraction is
not a content review. Build JSON first; --db explicitly publishes inactive rows.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sqlite3
import time
import unicodedata
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[1]
CEEC_DIR = ROOT / 'data/ceec_gsat'
SUBJECT_MAP = {'國綜': '國語文', '國寫': '國語文', '英文': '英語文',
               '數學A': '數學 A', '數學B': '數學 B', '社會': '社會', '自然': '自然'}
SUBJECT_CODE = {'國綜': 'chinese', '國寫': 'chinese-writing', '英文': 'english',
                '數學A': 'math-a', '數學B': 'math-b', '社會': 'social', '自然': 'natural'}
COLUMNS = ('id source_id question_type stem option_a option_b option_c option_d option_e '
           'answer explanation difficulty subject year term number unit concept grading status '
           'images source version active created_at updated_at').split()


def readable(value):
    # CJK compatibility forms such as 參 occur in official answer headings.
    # Do not apply NFKC to mathematical text: that destroys superscripts.
    return ''.join(unicodedata.normalize('NFKC', c) if '\uf900' <= c <= '\ufaff' else c
                   for c in value).replace('\x00', '')


def pdf_text(path):
    with fitz.open(path) as doc:
        return [readable(page.get_text()) for page in doc]


class AnswerKey(dict):
    """Raw official keys plus numbered answer cells, not an inferred numeric value."""
    cells: dict


def parse_answer_tables(tables):
    """Use answer columns, including merged parent-number / subblank columns."""
    answers, blanks = AnswerKey(), {}
    for rows in tables:
        if not rows:
            continue
        header = [re.sub(r'\s+', '', str(v or '')) for v in rows[0]]
        for ac, label in enumerate(header):
            if label != '答案' or ac == 0:
                continue
            for row in rows[1:]:
                if ac >= len(row):
                    continue
                number = re.sub(r'\s+', '', str(row[ac - 1] or ''))
                value = re.sub(r'\s+', '', str(row[ac] or ''))
                if not number or not value:
                    continue
                sub = re.fullmatch(r'(\d+)[-－](\d+)', number)
                if sub:
                    blanks.setdefault(sub[1], {})[int(sub[2])] = value
                elif number.isdigit():
                    if number in answers and answers[number] != value:
                        raise ValueError(f'Conflicting official answer for {number}')
                    answers[number] = value
    for number, values in blanks.items():
        if sorted(values) != list(range(1, max(values) + 1)):
            raise ValueError(f'Missing subblank for {number}')
        answers[number] = ''.join(values[i] for i in sorted(values))
    answers.cells = blanks
    return answers


def parse_choice_answers(exam_dir):
    files = sorted(exam_dir.glob('選擇*.pdf'))
    if not files:
        return {}
    with fitz.open(files[0]) as doc:
        return parse_answer_tables([t.extract() for p in doc for t in p.find_tables().tables])


def parse_nonchoice(exam_dir):
    files = sorted(exam_dir.glob('非選擇*.pdf'))
    if not files:
        return {}
    pages = pdf_text(files[0])
    corrections = exam_dir/'answer-heading-corrections.json'
    if corrections.exists():
        fix = json.loads(corrections.read_text())
        if fix['source_sha256'] != hashlib.sha256(files[0].read_bytes()).hexdigest():
            raise ValueError('Answer source changed; recheck heading correction')
        for page, change in fix['pages'].items():
            index = int(page)-1
            if pages[index].count(change['from']) != 1:
                raise ValueError('Heading correction does not match source')
            pages[index] = pages[index].replace(change['from'], change['to'], 1)
    text = '\n'.join(pages)
    results = {}
    markers = list(re.finditer(r'(?m)^\s*第\s*(\d+)\s*題[^\n]*', text))
    writing = list(re.finditer(r'(?m)^\s*第([一二])大?題[^\n]*', text))
    if not markers:
        markers = writing
    for i, m in enumerate(markers):
        number = {'一': '1', '二': '2'}.get(m[1], m[1])
        block = text[m.end():markers[i+1].start() if i+1 < len(markers) else len(text)].strip()
        # Store the full block: subparts can each have their own answer/rubric.
        if number in results:
            block = results[number]['answer']+'\n'+block
        results[number] = {'answer': block, 'explanation': block}
    # English mixed answers are a table rather than "第 n 題" headings.
    with fitz.open(files[0]) as doc:
        for page in doc:
            for t in page.find_tables().tables:
                rows = t.extract()
                if not rows:
                    continue
                header = [re.sub(r'\s+', '', str(v or '')) for v in rows[0]]
                if '題號' in header and '參考答案' in header:
                    nc, ac = header.index('題號'), header.index('參考答案')
                    body_rows = rows[1:]
                elif exam_dir.name.endswith('_英文') and re.fullmatch(r'\d+[A-Z]?', str(rows[0][0] or '').strip()) and len(rows[0]) == 2:
                    nc, ac, body_rows = 0, 1, rows
                else:
                    continue
                for row in body_rows:
                    n, a = str(row[nc] or '').strip(), str(row[ac] or '').strip()
                    match = re.fullmatch(r'(\d+)[A-Z]?', n)
                    if match and a:
                        number = match[1]
                        alternatives = [str(v).strip() for v in row[ac:] if v]
                        value = n + ': ' + ' / '.join(alternatives)
                        previous = results.get(number, {}).get('answer', '')
                        results[number] = {'answer': (previous+'\n'+value).strip(), 'explanation': page.get_text()}
    return results


def clean_pdf_pages(pdf_path):
    pages = pdf_text(pdf_path)
    result = []
    for page in pages:
        lines = [line.strip() for line in page.splitlines()]
        lines = [l for l in lines if l and not re.fullmatch(
            r'(?:第\s*\d+\s*頁|共\s*\d+\s*頁|[-－]\s*\d+\s*[-－]|\d{3}年學測|請記得在答題卷.*)', l)]
        result.append('\n'.join(lines))
    return result


def option_map(text):
    text = text.translate(str.maketrans('ＡＢＣＤＥＦＧＨＩＪ１２３４５', 'ABCDEFGHIJ12345'))
    matches = list(re.finditer(r'[（(]\s*([A-J1-5])\s*[）)]\s*', text))
    # Options must start at A/1 and be consecutive. Ignore unrelated labels.
    groups, group = [], []
    for m in matches:
        label = m[1]
        if label in ('A', '1'):
            if len(group) >= 2:
                groups.append(group)
            group = [m]
        elif group and ord(label) == ord(group[-1][1]) + 1:
            group.append(m)
        else:
            if len(group) >= 2:
                groups.append(group)
            group = []
    if len(group) >= 2:
        groups.append(group)
    if not groups:
        return text.strip(), {}
    chosen = max(groups, key=len)
    opts = {}
    for i, m in enumerate(chosen):
        end = chosen[i+1].start() if i+1 < len(chosen) else len(text)
        opts[m[1]] = text[m.end():end].strip()
    return text[:chosen[0].start()].strip(), opts


def extract_options(text):
    stem, opts = option_map(text)
    values = list(opts.values())
    return (stem, *(values[i] if i < len(values) else None for i in range(5)))


def record(year, subject, number, stem, answer, explanation='', qtype='非選題', opts=None):
    code = SUBJECT_CODE[subject]
    suffix = str(number)
    sid = f'gsat-{year}-{code}-{suffix}'
    opts = opts or {}
    row = dict(id=sid, source_id=sid, question_type=qtype, stem=stem,
               answer=answer, explanation=explanation, difficulty='', subject=SUBJECT_MAP[subject],
               year=year, term='學科能力測驗', number=str(number), unit=f'{year} 學測 {subject}',
               concept=f'{SUBJECT_MAP[subject]}歷屆試題', grading='manual', status='pending_review',
               images='[]', source='試題內容.pdf', active=0, options=opts,
               content_status='source_reference', source_paper=f'{year}_{subject}')
    values = list(opts.values())
    row.update({f'option_{letter}': values[i] if i < len(values) else None
                for i, letter in enumerate('abcde')})
    return row


def source_evidence(rows, exam_dir):
    with fitz.open(exam_dir/'試題內容.pdf') as doc:
        page_texts = [page.get_text() for page in doc]
        sha = hashlib.sha256((exam_dir/'試題內容.pdf').read_bytes()).hexdigest()
        for q in rows:
            q['source_sha256'] = sha
            q['source_pages'] = list(range(1, len(doc)+1))
            # Full paper is retained for passages and diagrams; page hints only
            # narrow the initial viewer location, never truncate source context.
            n = str(q['number'])
            label = None
            if q['source_paper'].endswith('_國寫'):
                label = r'(?m)^\s*'+('一' if n=='1' else '二')+r'\s*、'
            elif q.get('unit')=='中譯英':
                label = r'(?m)^\s*一\s*、\s*中譯英'
            elif q.get('unit')=='英文寫作':
                label = r'(?m)^\s*二\s*、\s*英文作文'
            if label:
                hits = [i+1 for i,value in enumerate(page_texts) if re.search(label,value)]
                if hits:q['page_hint']=hits[0]
            elif n.isdigit():
                pattern = re.compile(rf'(?m)^\s*{n}\s*(?:[.．]|[-－]\s*\d+)')
                hits = [i+1 for i, value in enumerate(page_texts) if pattern.search(value)]
                if hits:
                    q['page_hint'] = hits[0]
    return rows


def parse_chinese_writing(year, exam_dir):
    text = '\n'.join(clean_pdf_pages(exam_dir/'試題內容.pdf'))
    markers = list(re.finditer(r'(?m)^\s*([一二])\s*[、．.]', text))
    if len(markers) != 2:
        raise ValueError(f'{year} 國寫: expected two full writing prompts')
    rubrics = sorted(exam_dir.glob('非選擇*.pdf'))
    rubric = '\n'.join(pdf_text(rubrics[0])) if rubrics else ''
    rows = []
    for i, m in enumerate(markers):
        body = text[m.end():markers[i+1].start() if i+1<len(markers) else len(text)].strip()
        if len(body) < 80 or len(rubric) < 80:
            raise ValueError(f'{year} 國寫 {i+1}: incomplete source extraction')
        rows.append(record(year, '國寫', i+1, body, rubric, rubric))
    return source_evidence(rows, exam_dir)


def english_writing(year, exam_dir, full_text):
    files = sorted(exam_dir.glob('非選擇*.pdf'))
    nc = '\n'.join(pdf_text(files[0])) if files else ''
    # Both prompts come from the question paper, not a description in the rubric.
    part = re.split(r'第參部分[、，,]?', full_text)[-1]
    m = re.search(r'中譯英[^\n]*\n([\s\S]*?)(?=二[、．.]\s*英文作文)', part)
    if not m:
        raise ValueError(f'{year}: missing translation section')
    tr = list(re.finditer(r'(?m)^\s*([12])[.．]\s*', m[1]))
    if len(tr) != 2:
        raise ValueError(f'{year}: missing translation prompts')
    translation_rubric = re.split(r'(?m)^\s*中譯英\s*$', nc)[-1]
    translation_rubric = re.split(r'(?m)^\s*英文作文\s*$', translation_rubric)[0].strip()
    essay_rubric = re.split(r'(?m)^\s*英文作文\s*$', nc)[-1].strip()
    rows = []
    for i, marker in enumerate(tr):
        prompt = m[1][marker.end():tr[i+1].start() if i+1<len(tr) else len(m[1])].strip()
        row = record(year,'英文',f'translation-{i+1}',prompt,translation_rubric,translation_rubric)
        row.update(number=f'非選-{i+1}', unit='中譯英')
        rows.append(row)
    essay = re.split(r'二[、．.]\s*英文作文[^\n]*', part, maxsplit=1)
    if len(essay)!=2 or len(essay[1].strip())<50:
        raise ValueError(f'{year}: missing essay prompt')
    row = record(year,'英文','essay',essay[1].strip(),essay_rubric,essay_rubric)
    row.update(number='作文', unit='英文寫作')
    rows.append(row)
    return rows


def parse_standard_exam(year, subject_raw, exam_dir):
    full_text = '\n'.join(clean_pdf_pages(exam_dir/'試題內容.pdf'))
    # Exclude worked answer-sheet examples in the cover and later translation
    # numbers, which restart at 1.
    text = re.split(r'第壹部分[、，,]?', full_text, maxsplit=1)[-1]
    if subject_raw=='英文':
        text = re.split(r'第參部分[、，,]?', text)[0]
    answers = parse_choice_answers(exam_dir)
    nonchoice = parse_nonchoice(exam_dir)
    spans = {}
    last = 0
    for n in sorted(map(int, answers)):
        pat = re.compile(rf'(?m)^\s*{n}\s*(?:[.．]\s*|[-－]\s*(\d+)\s*)')
        m = pat.search(text, last)
        if m:
            spans[n] = (m.start(), m.end())
            last = m.start()
            if m[1] and int(m[1]) > n and int(m[1])-n<5:
                for sub in range(n+1,int(m[1])+1):
                    spans[sub] = (m.start(), m.end())
    groups = []
    group_pattern = re.compile(r'(?m)^\s*(?:第\s*)?(\d+)\s*(?:[-－~～至到])\s*(\d+)\s*(?:題)?\s*[^\n]*(?:題組|閱讀)[^\n]*')
    for m in group_pattern.finditer(text):
        start,end=map(int,m.groups())
        if start>=end or end-start>20:
            continue
        next_q = min((v[0] for k,v in spans.items() if start<=k<=end and v[0]>m.start()), default=len(text))
        groups.append((start,end,text[m.start():next_q].strip()))
    sections = list(re.finditer(r'(?m)^\s*[一二三四五六七八九十]+[、．.]\s*[^\n]+',text))
    rows=[]
    for n in sorted(map(int,answers)):
        pos = spans.get(n)
        shared = next((v for start,end,v in groups if start<=n<=end),'')
        if subject_raw=='英文' and 21<=n<=34:
            name = '文意選填' if n<=30 else '篇章結構'
            sec = next((m for m in sections if name in m[0]),None)
            if not sec:
                raise ValueError(f'{year} English {n}: missing shared section')
            end = min((m.start() for m in sections if m.start()>sec.start()),default=len(text))
            raw = text[sec.start():end].strip()
            stem,opts = raw, {}
            qtype='選填題'
        else:
            if not pos:
                raise ValueError(f'{year} {subject_raw} {n}: missing question anchor')
            end=min((v[0] for v in spans.values() if v[0]>pos[0]),default=len(text))
            raw=text[pos[0]:end].strip()
            stem,opts=option_map(raw)
            if shared:
                stem='【共用題組材料】\n'+shared+'\n\n'+stem
            ans=answers[str(n)]
            if ans in ('／','/'):
                qtype='非選題';stem=(shared+'\n\n' if shared else '')+raw;opts={}
            elif ',' in ans or (re.fullmatch('[A-J]+',ans) and len(ans)>1):
                qtype='多選題'
            elif len(opts)>=2:
                qtype='單選題'
            elif '數學' in subject_raw:
                qtype='選填題'
            else:
                # Preserve full source text; do not pretend options were parsed.
                qtype='單選題'
        key=answers[str(n)];nc=nonchoice.get(str(n),{})
        answer=nc.get('answer','') if key in ('／','/') else key
        if not answer:
            raise ValueError(f'{year} {subject_raw} {n}: missing reference answer')
        cells=getattr(answers,'cells',{}).get(str(n))
        if cells:
            answer='選填題各格答案：'+ '；'.join(f'{n}-{i}：{cells[i]}' for i in sorted(cells))
        row=record(year,subject_raw,n,stem,answer,nc.get('explanation',''),qtype,opts)
        if cells:row['answer_cells']=cells
        if qtype in ('單選題','多選題') and (len(opts)<2 or any(not value for value in opts.values())):
            row['content_status']='options_in_original'
            row['flags']=['圖示或共用選項請閱讀原卷']
        rows.append(row)
    if subject_raw=='英文':
        rows.extend(english_writing(year,exam_dir,full_text))
    return source_evidence(rows,exam_dir)


def collect(directory):
    rows=[]
    for year in range(111,116):
        for subject in SUBJECT_MAP:
            d=directory/f'{year}_{subject}'
            batch=parse_chinese_writing(year,d) if subject=='國寫' else parse_standard_exam(year,subject,d)
            print(f'{year} {subject}: {len(batch)}',flush=True)
            rows.extend(batch)
    if len({q['id'] for q in rows})!=len(rows):
        raise ValueError('duplicate source IDs')
    return rows


def store(rows, path):
    """An explicit transaction; historical active practice versions stay intact."""
    conn=sqlite3.connect(path)
    try:
        with conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS gsat_questions (
                id TEXT PRIMARY KEY, source_id TEXT NOT NULL, question_type TEXT NOT NULL,
                stem TEXT NOT NULL, option_a TEXT, option_b TEXT, option_c TEXT, option_d TEXT,
                option_e TEXT, answer TEXT, explanation TEXT, difficulty TEXT, subject TEXT NOT NULL,
                year INTEGER, term TEXT, number TEXT, unit TEXT, concept TEXT, grading TEXT,
                status TEXT, images TEXT, source TEXT, version TEXT, active INTEGER NOT NULL DEFAULT 0,
                created_at REAL, updated_at REAL)''')
            now=time.time()
            for row in rows:
                q=dict(row)
                q.update(version=hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16],
                         active=0,created_at=now,updated_at=now)
                for table in ('gsat_questions','questions'):
                    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                        continue
                    if conn.execute(f'SELECT 1 FROM {table} WHERE id=? AND active=1',(q['id'],)).fetchone():
                        raise ValueError('Refusing to overwrite active practice question '+q['id'])
                    updates=', '.join(f'{col}=excluded.{col}' for col in COLUMNS if col not in ('id','created_at'))
                    conn.execute(f"INSERT INTO {table} ({','.join(COLUMNS)}) VALUES ({','.join('?' for _ in COLUMNS)}) ON CONFLICT(id) DO UPDATE SET {updates}",
                                 [q.get(col) for col in COLUMNS])
    finally:
        conn.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=CEEC_DIR)
    p.add_argument('--output',type=Path,default=ROOT/'data/private/gsat-questions.complete.json')
    p.add_argument('--db',type=Path)
    args=p.parse_args()
    rows=collect(args.source)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps({'questions':rows},ensure_ascii=False,indent=2))
    if args.db:
        store(rows,args.db)
    print(f'Total: {len(rows)}; all inactive, pending content review.')


if __name__=='__main__':
    main()
