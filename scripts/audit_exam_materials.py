#!/usr/bin/env python3
"""Verify private exam collections without equating source coverage with review."""
import argparse
import hashlib
import json
from pathlib import Path
import fitz


def audit(private):
    root=private.resolve();failures=[];papers=[];seen=set();files=0;indexed=0
    for track in ('term','gsat'):
        path=private/(track+'.json')
        if not path.is_file():
            failures.append(track+': missing collection');continue
        for item in json.loads(path.read_text()):
            iid=item['id']
            if iid in seen:failures.append(iid+': duplicate paper ID')
            seen.add(iid)
            for asset in item['assets']:
                p=(private/asset['path']).resolve();files+=1
                if not p.is_relative_to(root) or not p.is_file():
                    failures.append(iid+': missing or unsafe asset');continue
                if hashlib.sha256(p.read_bytes()).hexdigest()!=asset['sha256']:
                    failures.append(iid+': source checksum mismatch')
                try:
                    with fitz.open(p) as doc:
                        if len(doc)!=asset.get('pages') or not len(doc):failures.append(iid+': page count mismatch')
                        for page in doc:page.get_text()
                except (RuntimeError,ValueError):failures.append(iid+': unreadable PDF')
            index=(private/item.get('question_index','')).resolve()
            if not index.is_relative_to(root) or not index.is_file():
                failures.append(iid+': missing or unsafe index');continue
            rows=json.loads(index.read_text());indexed+=len(rows)
            if len(rows)!=item.get('question_count') or not rows:failures.append(iid+': missing index entries')
            if len({q['id'] for q in rows})!=len(rows):failures.append(iid+': duplicate question IDs')
            if track=='gsat':
                for q in rows:
                    if not q.get('stem','').strip() or not q.get('answer','').strip():failures.append(q['id']+': empty question or answer')
                    if q.get('active')!=0 or q.get('status')!='pending_review':failures.append(q['id']+': unreviewed question activated')
                    if any(s in q.get('stem','') for s in ['請依試卷指示與引導主題撰寫一篇英文作文','【國寫 第一題（知性統整判斷）】\n請依文章內容回答問題。']):failures.append(q['id']+': placeholder prompt')
            papers.append({'id':iid,'track':track,'indexed_records':len(rows),
                           'missing_source_answer':item.get('answer_status')=='not_supplied'})
    return {'files_passed':not failures,'papers':len(papers),'files':files,'indexed_records':indexed,
            'missing_source_answer_papers':sum(p['missing_source_answer'] for p in papers),
            'content_review_complete':False,'limitations':'File verification and source indexes do not establish per-question text or answer correctness.',
            'failures':failures,'paper_details':papers}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();report=audit(a.private)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='paper_details'},ensure_ascii=False))
    if not report['files_passed']:raise SystemExit(1)


if __name__=='__main__':main()
