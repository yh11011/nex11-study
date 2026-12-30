#!/usr/bin/env python3
"""Verify explicitly authored private reference programs in the production sandbox.

Only run on reviewed overlays; this is not a downloaded-code execution pipeline.
Writes reviewed evidence atomically after every problem succeeds.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import sys
import threading
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apcs_worker import Runner, evaluate
from apcs import digest


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--private',type=Path,default=ROOT/'data/private')
    parser.add_argument('--jobs',type=int,default=1)
    parser.add_argument('--continue-on-error',action='store_true')
    parser.add_argument('--only',nargs='*')
    args=parser.parse_args();folder=args.private/'apcs'
    bank=json.loads((folder/'candidate.json').read_text());problems={p['id']:p for p in bank['problems']}
    overlays=json.loads((folder/'test-overlays.json').read_text())
    runner=Runner((folder/'runtime-image.txt').read_text().strip(),folder/'verification-jobs','verification')
    runner.cleanup()
    save_lock=threading.Lock()
    only_set=set(args.only) if args.only else None

    def verify_one(pid):
        overlay=overlays[pid]
        p={**problems[pid],**overlay}
        fingerprint=digest(p['samples']+p['tests'])
        ref_hash=hashlib.sha256(overlay['reference_code'].encode()).hexdigest()
        review=overlay['test_review']
        if review.get('sandbox')=='verified' and review.get('runtime')==runner.image and review.get('test_sha256')==fingerprint and review.get('reference_sha256')==ref_hash:
            print(pid,'existing evidence verified',flush=True)
            return pid, None
        result=evaluate(runner,p,overlay['reference_code'],'judge')
        if result['verdict']!='AC':
            return pid, f'{pid}: reference failed {result}'
        wrong=evaluate(runner,p,'print("__WRONG_OUTPUT_SENTINEL__")','judge')
        if wrong['verdict'] not in ('WA',):
            print('negative diagnostic',runner.run('print("__WRONG_OUTPUT_SENTINEL__")',p['samples'][0]['input']),flush=True)
            return pid, f'{pid}: negative control failed {wrong}'
        with save_lock:
            overlay['judge_ready']=True;overlay['judge_label']='Study 自建評測'
            overlay['test_review'].update(sandbox='verified',runtime=runner.image,test_sha256=fingerprint,reference_sha256=ref_hash)
            target=folder/'test-overlays.json';temp=target.with_suffix('.verified.json');temp.write_text(json.dumps(overlays,ensure_ascii=False,indent=2));temp.replace(target)
        print(pid,result['passed'],'cases verified',flush=True)
        return pid, None

    pids=[pid for pid in overlays if only_set is None or pid in only_set]
    failures=[]
    try:
        if args.jobs<=1:
            for pid in pids:
                _, err=verify_one(pid)
                if err:
                    if args.continue_on_error:
                        print('FAIL:',err,flush=True);failures.append(err)
                    else:
                        raise ValueError(err)
        else:
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                futs={pool.submit(verify_one,pid):pid for pid in pids}
                for fut in as_completed(futs):
                    _, err=fut.result()
                    if err:
                        if args.continue_on_error:
                            print('FAIL:',err,flush=True);failures.append(err)
                        else:
                            raise ValueError(err)
    finally:
        runner.cleanup()
    if failures:
        print(f'FAILED {len(failures)} problems:',flush=True)
        for e in failures: print('  -',e,flush=True)
        sys.exit(1)

if __name__=='__main__':main()
