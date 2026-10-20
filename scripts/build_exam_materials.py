#!/usr/bin/env python3
"""Build private, complete original-paper collections without changing practice.

Every source PDF is retained byte-for-byte. Markdown text is an auxiliary index,
never a reason to call a question reviewed or invent a missing answer. Run after
extract_all_gsat.py. Output can be staged outside data/private for validation.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
import fitz
from scripts.extend_all_subjects import metadata, section, context, answer_is_missing
from scripts.extract_all_gsat import readable
from scripts.normalize_question_structure import source_id, MD_SUBJECTS
from scripts.import_pdf_questions import load_layouts, extract_records, source_index


def write_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2))
    temp.replace(path)


def text_normalize(s):
    return re.sub(r'\s+','',s).replace('（','(').replace('）',')')


def locate(pages, body, number):
    """Only a navigation hint. All source pages remain available."""
    candidates=[text_normalize(line) for line in body.splitlines() if len(text_normalize(line))>=18]
    for line in candidates[:5]:
        for i,text in enumerate(pages):
            if line[:35] in text_normalize(text):
                return i+1
    if number.isdigit():
        pattern=re.compile(rf'(?m)^\s*(?:\(\s*\)\s*)?{int(number)}\s*[.．、]')
        for i,text in enumerate(pages):
            if pattern.search(text):
                return i+1
    return 1


def markdown_record(path, base, pages):
    text=path.read_text(); number=metadata(text,'題號',path.stem)
    prompt=section(text,'題目內容'); shared=context(text)
    body=(shared+'\n\n'+prompt).strip()
    answer=metadata(text,'正確答案')
    flags=[]
    if len(text_normalize(body))<12:
        flags.append('題目文字不足，請閱讀完整原卷')
    if re.search('參考答案|試題詳解|簡答對照表',prompt) or re.match(r'^\s*\d+[.．、]\s*\([A-E]\)[。．]',prompt):
        flags.append('逐題文字疑似混入解析，請以原卷為準')
    if any(word in text+path.name for word in ['聽力','Listen to','Listening']):
        flags.append('聽力題：來源未提供音檔，需另備音檔或逐字稿')
    if answer_is_missing(answer):
        answer='';flags.append('逐題來源未明列可靠答案，請核對原卷答案／評分資料')
    sid='term-source-'+hashlib.sha256(str(path.relative_to(base)).encode()).hexdigest()[:20]
    return {'id':sid,'source_id':sid,'number':number,'section':metadata(text,'大題',path.stem.split('_第')[0]),
            'stem':body,'answer':answer,'explanation':'','content_status':'source_reference',
            'question_type':path.stem.split('_第')[0], 'flags':flags,
            'page_hint':locate(pages,body,re.sub(r'第|題','',number)),
            'source_markdown_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


def pdf_index(pages, paper_id):
    """Index unstructured sources without inventing question text or answers."""
    rows=[]
    for i,text in enumerate(pages):
        matches=list(re.finditer(r'(?m)^\s*(?:[（(]\s*[）)]\s*)?(\d{1,3})\s*[.．、]\s*',text))
        for j,m in enumerate(matches):
            body=text[m.start():matches[j+1].start() if j+1<len(matches) else len(text)].strip()
            if len(text_normalize(body))<12:continue
            rows.append({'id':f'{paper_id}-p{i+1}-q{m[1]}-{j}', 'number':m[1],
                         'section':'原卷題號定位','stem':body,'answer':'','explanation':'',
                         'question_type':'原卷題號定位','content_status':'source_reference',
                         'page_hint':i+1,'flags':['逐題文字尚待校對，跨頁題目及答案請閱讀完整原卷']})
    if not rows:
        rows=[{'id':f'{paper_id}-p{i+1}','number':f'原卷第 {i+1} 頁','section':'原卷頁面定位',
               'stem':text.strip(),'answer':'','explanation':'','question_type':'原卷頁面定位',
               'content_status':'source_reference','page_hint':i+1,
               'flags':['此卷未有可靠逐題文字，請直接閱讀原卷頁面']} for i,text in enumerate(pages)]
    return rows


def build(source, private, gsat_questions):
    layouts={p['source_filename']:p for p in load_layouts(private)}
    base=source/'高二歷屆md版';pdf_dir=base/'原始PDF'
    paths=sorted(p for p in pdf_dir.glob('*.pdf') if '高二' in p.name)
    if not paths:
        raise ValueError('No 高二 source papers')
    by_source=defaultdict(list)
    unmapped=[]
    for path in sorted(base.glob('*/*/*/*.md')):
        if '_第' not in path.stem:
            continue
        original=metadata(path.read_text(),'來源檔案')
        by_source[original].append(path)
        if not (pdf_dir/original).is_file():
            unmapped.append(str(path.relative_to(base)))
    evidence_path=private/'exam-paper-evidence.json'
    paper_evidence=json.loads(evidence_path.read_text()) if evidence_path.exists() else {}
    answers_path=private/'answer-evidence.json'
    answer_evidence=json.loads(answers_path.read_text()) if answers_path.exists() else {}
    applied_answers=set()
    term=[]; counts=Counter()
    for path in paths:
        data=path.read_bytes(); sha=hashlib.sha256(data).hexdigest()
        with fitz.open(path) as doc:
            pages=[readable(p.get_text()) for p in doc]
        name=f'exam-papers/{sha}.pdf';dest=private/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():
            if hashlib.sha256(dest.read_bytes()).hexdigest()!=sha:
                raise ValueError('Corrupt immutable paper '+str(dest))
        else:
            shutil.copy2(path,dest)
        m=re.search(r'(\d{3})([12])([123])(.+?)高二',path.name)
        if not m:
            raise ValueError('Unknown source filename '+path.name)
        year,semester,exam=map(int,m.groups()[:3]);subject=m[4]
        subject={'數學':'數學 B' if '數B' in path.name else '數學 A'}.get(subject,subject)
        iid='term-'+sha[:20]
        questions=[]
        for md in by_source.get(path.name,[]):
            q=markdown_record(md,base,pages)
            relative=md.relative_to(base)
            if relative.parts[0] in MD_SUBJECTS and relative.parts[1]=='1-高二上_第1次段考':
                sid=source_id(MD_SUBJECTS[relative.parts[0]],md,md.read_text())
                fix=answer_evidence.get(sid)
                if fix:
                    if fix['source_sha256']!=sha:raise ValueError('Indexed answer evidence source mismatch')
                    q['answer']=fix['answer']
                    q['flags']=[f for f in q['flags'] if not f.startswith('逐題來源未明列可靠答案')]
                    applied_answers.add(sid)
            questions.append(q)
        if not questions:
            questions=pdf_index(pages,iid)
        questions.sort(key=lambda q:(q['page_hint'],q['section'],int(re.sub(r'\D','',q['number']) or 0)))
        index=f'exam-index/{iid}.json';write_json(private/index,questions)
        # No keyword heuristic is allowed to certify answer completeness.
        answer_pages=[i+1 for i,p in enumerate(pages) if re.search('參考答案|試題答案|試題詳解|科答案|科試題解答|答案卷|答案與解析|簡答',p)]
        review=paper_evidence.get(sha)
        answer_status='unconfirmed'
        if review:
            if review.get('source_filename')!=path.name:raise ValueError('Paper review source mismatch')
            answer_pages=review['answer_pages']
            if any(not 1<=n<=len(pages) for n in answer_pages):raise ValueError('Invalid reviewed answer page')
            answer_status=review['answer_status']
        flags=[]
        if answer_status=='not_supplied':flags.append('來源未附答案或評分原則，仍待補件')
        elif not answer_pages:flags.append('原卷答案附頁位置尚待核對')
        if any('聽力' in f for q in questions for f in q['flags']):flags.append('含聽力題，來源未附音檔')
        if review:flags.extend(review.get('notes',[]))
        term.append({'id':iid,'track':'term','title':f'{year} 學年度高二{subject} · {"上" if semester==1 else "下"}學期第 {exam} 次段考',
                     'subject':subject,'year':year,'semester':semester,'exam':exam,'visibility':'owner','owner_user_id':'1',
                     'description':'完整來源原卷，保留文章、公式與圖表；逐題文字供搜尋定位，作答與核對以原卷為準。',
                     'rights':'來源試題與參考資料保留私人使用。','source_url':'',
                     'source_filename':path.name,'source_sha256':sha,'question_index':index,'question_count':len(questions),
                     'answer_page_hints':answer_pages,'answer_status':answer_status,'material_flags':flags,
                     'assets':[{'name':'完整原卷（含來源所附答案）','path':name,'sha256':sha,'size':len(data),'pages':len(pages),'visibility':'owner'}]})
        if path.name in layouts:
            questions=source_index(extract_records(term[-1],layouts[path.name],private,private/'generated/term-question-crops'))
            write_json(private/index,questions)
            term[-1]['question_count']=len(questions)
        counts['term_papers']+=1;counts['term_indexed_records']+=len(questions)
        counts['term_markdown_questions']+=len(by_source.get(path.name,[]))
    # Add indexes to existing GSAT records; preserve IDs, ownership, progress and
    # all original asset visibility rather than re-importing official downloads.
    gsat=json.loads((private/'gsat.json').read_text())
    extracted=json.loads(gsat_questions.read_text())['questions']
    for item in gsat:
        key=f"{item['year']}_{item['subject']}"
        rows=[q for q in extracted if q['source_paper']==key]
        if not rows:
            raise ValueError('No extracted questions for '+key)
        index=f"exam-index/{item['id']}.json";write_json(private/index,rows)
        item.update(question_index=index,question_count=len(rows),material_flags=[])
        for asset in item['assets']:
            path=private/asset['path']
            if hashlib.sha256(path.read_bytes()).hexdigest()!=asset['sha256']:
                raise ValueError('GSAT source hash mismatch')
            with fitz.open(path) as doc:asset['pages']=len(doc)
        counts['gsat_papers']+=1;counts['gsat_indexed_questions']+=len(rows)
    if set(answer_evidence)-applied_answers:
        raise ValueError('Answer evidence lacks a corresponding source index')
    counts['term_answer_references_recovered']=len(applied_answers)
    report={'counts':dict(counts),'missing_markdown_source':unmapped,
            'term_papers_without_markdown':[i['source_filename'] for i in term if not by_source.get(i['source_filename'])],
            'term_papers_without_index':[i['source_filename'] for i in term if not i['question_count']],
            'term_answer_scope_unconfirmed':[i['source_filename'] for i in term if not i['answer_page_hints'] and i['answer_status']!='not_supplied'],
            'term_missing_source_answers':[i['source_filename'] for i in term if i['answer_status']=='not_supplied'],
            'term_papers_missing_audio':[i['source_filename'] for i in term if any('聽力' in x for x in i['material_flags'])],
            'limitations':'Original PDFs are complete copies; text extraction and answer scope are not a per-question content review.'}
    write_json(private/'term.json',term)
    write_json(private/'gsat.json',gsat)
    write_json(private/'exam-materials-report.json',report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=Path('/home/ubuntu/study-source'))
    p.add_argument('--private',type=Path,required=True,help='Stage a private copy of gsat.json and gsat/ here first')
    p.add_argument('--gsat-questions',type=Path,required=True)
    a=p.parse_args()
    report=build(a.source,a.private,a.gsat_questions)
    print(json.dumps(report['counts'],ensure_ascii=False))
    print('Unmapped Markdown:',len(report['missing_markdown_source']))
    print('No Markdown index:',len(report['term_papers_without_markdown']))
    print('Answer range unconfirmed:',len(report['term_answer_scope_unconfirmed']))


if __name__=='__main__':main()
