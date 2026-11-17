#!/usr/bin/env python3
"""Verify explicitly authored private reference programs in the production sandbox.

Only run on reviewed overlays; this is not a downloaded-code execution pipeline.
Writes reviewed evidence atomically after every problem succeeds.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apcs_worker import Runner, evaluate
from apcs import digest


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--private',type=Path,default=ROOT/'data/private')
    args=parser.parse_args();folder=args.private/'apcs'
    bank=json.loads((folder/'candidate.json').read_text());problems={p['id']:p for p in bank['problems']}
    overlays=json.loads((folder/'test-overlays.json').read_text())
    runner=Runner((folder/'runtime-image.txt').read_text().strip(),folder/'verification-jobs','verification')
    for pid,overlay in overlays.items():
        p={**problems[pid],**overlay}
        fingerprint=digest(p['samples']+p['tests'])
        review=overlay['test_review']
        if review.get('sandbox')=='verified' and review.get('runtime')==runner.image and review.get('test_sha256')==fingerprint and review.get('reference_sha256')==hashlib.sha256(overlay['reference_code'].encode()).hexdigest():
            print(pid,'existing evidence verified',flush=True);continue
        result=evaluate(runner,p,overlay['reference_code'],'judge')
        if result['verdict']!='AC':raise ValueError(f'{pid}: reference failed {result}')
        wrong=evaluate(runner,p,'print(0)','judge')
        if wrong['verdict'] not in ('WA',):
            print('negative diagnostic',runner.run('print(0)',p['samples'][0]['input']),flush=True)
            raise ValueError(f'{pid}: negative control failed {wrong}')
        overlay['judge_ready']=True;overlay['judge_label']='Study 自建評測'
        overlay['test_review'].update(sandbox='verified',runtime=runner.image,test_sha256=digest(p['samples']+p['tests']),reference_sha256=hashlib.sha256(overlay['reference_code'].encode()).hexdigest())
        print(pid,result['passed'],'cases verified',flush=True)
        target=folder/'test-overlays.json';temp=target.with_suffix('.verified.json');temp.write_text(json.dumps(overlays,ensure_ascii=False,indent=2));temp.replace(target)

if __name__=='__main__':main()
