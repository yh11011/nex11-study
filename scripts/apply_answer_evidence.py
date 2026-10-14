"""Apply private, source-bound answer evidence without certifying prompt quality.

An answer repair must match both its original source and exact question content.
Statuses and grading remain unchanged; a full content review is a separate step.
"""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
from scripts.question_quality import fingerprint


def apply_answers(catalog, evidence):
    result=copy.deepcopy(catalog)
    by_id={q['source_id']:q for q in result['questions']}
    if set(evidence)-set(by_id):
        raise ValueError('Answer evidence references unknown source IDs')
    changed=0
    for sid,fix in evidence.items():
        q=by_id[sid]
        if q.get('source_sha256')!=fix.get('source_sha256'):
            raise ValueError(sid+': source changed')
        if not fix.get('answer') or not fix.get('pages') or not fix.get('basis'):
            raise ValueError(sid+': incomplete answer evidence')
        if q.get('answer')==fix['answer']:
            if fingerprint(q)!=fix.get('result_fingerprint'):
                raise ValueError(sid+': content changed after answer repair')
            continue
        if fingerprint(q)!=fix.get('question_fingerprint'):
            raise ValueError(sid+': prompt changed since answer review')
        if q.get('quality_review',{}).get('status')=='verified':
            raise ValueError(sid+': use full question review for verified content')
        q['answer']=fix['answer']
        if fingerprint(q)!=fix.get('result_fingerprint'):
            raise ValueError(sid+': repaired content fingerprint does not match')
        changed+=1
    return result,{'changed':changed,'evidence_records':len(evidence)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for flag in ('catalog','evidence','output'):
        p.add_argument('--'+flag,type=Path,required=True)
    a=p.parse_args()
    if a.catalog.resolve()==a.output.resolve():p.error('Stage repairs in a separate output')
    result,report=apply_answers(json.loads(a.catalog.read_text()),json.loads(a.evidence.read_text()))
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(report))


if __name__=='__main__':main()
