#!/usr/bin/env python3
"""Local-only acceptance: fixtures, graders, intended state, start/health/reset.
No vulnerability exploitation or external targets. Evidence stays private.
"""
import argparse,hashlib,json,os,re,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ctf_path import ROWS
from ctf_education import load
from ctf_runtime import RuntimeManager
from ctf_readiness import runtime_fingerprint
ROOT=Path(__file__).resolve().parents[1]

def audit(private,services=True):
    originals=json.loads((private/'ctf.json').read_text());overlay=json.loads((private/'ctf-learning-overrides.json').read_text())
    items={i['id']:dict(i,**overlay.get(i['id'],{})) for i in originals}
    items.update({i['id']:i for i in load(private)})
    report={'path':'ctf-learning-path-v1','tested_at':time.time(),'items':[],'scope':'own local sandbox only'}
    runtime=RuntimeManager(ROOT,private)
    try:
        for pos,(_,iid,_) in enumerate(ROWS,1):
            i=items[iid];entry={'id':iid,'position':pos,'passed':False}
            try:
                assert i['description'].strip() and i['flag_hashes'] and len(i['hints'])==3
                assert len(i['learning_card'])==4
                assert i['path_position']==pos
                for a in i['assets']:
                    p=private/a['path']
                    assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(private.resolve())
                    assert hashlib.sha256(p.read_bytes()).hexdigest()==a['sha256']
                if i['mode']=='offline':assert i['assets']
                flags=re.findall(r'(?:flag|csawctf|study|CSAW|FLAG)\{[^}\n]+\}',i.get('solution',''))
                folder=private/i['source_path']
                if (folder/'challenge.json').exists():
                    raw=json.loads((folder/'challenge.json').read_text()).get('flag')
                    if isinstance(raw,str):flags.append(raw)
                assert any(hashlib.sha256(f.encode()).hexdigest() in i['flag_hashes'] for f in flags),'No expected flag matches grader'
                entry.update(attachments=len(i['assets']),checksums=True,grader=True,metadata=True)
                if i['mode']=='service':
                    if not services:entry['skipped']='service lifecycle not requested';report['items'].append(entry);continue
                    candidate=dict(i,readiness='ready')
                    first=runtime.start('readiness-audit',candidate)
                    assert first['healthy']
                    # Only fixture/state inspection; no solving or attack requests.
                    if iid.startswith('edu-'):
                        import urllib.request
                        with urllib.request.urlopen('http://127.0.0.1:'+str(first['port'])+'/health',timeout=5) as r:assert r.read()==b'education-ready'
                        assert json.loads((folder/'service.json').read_text())['flag'] in flags
                    second=runtime.start('readiness-audit',candidate,reset=True)
                    assert second['healthy']
                    entry.update(start=True,healthcheck=True,reset=True,loopback=True,runtime_fingerprint=runtime_fingerprint(private,iid))
                    runtime.stop('readiness-audit',iid)
                    i.update(readiness='ready',readiness_label='可一鍵啟動的隔離環境',blockers=[],runtime_status='固定映像；Start Challenge 啟動、Reset Sandbox 重置。',sandbox_guide='')
                entry['passed']=True
                if iid in overlay:overlay[iid].update({k:i[k] for k in ('readiness','readiness_label','blockers','runtime_status','sandbox_guide') if k in i})
                else:
                    (folder/'manifest.json').write_text(json.dumps(i,ensure_ascii=False,indent=2))
            except Exception as e:
                entry['error']=str(e)
                if iid in overlay:overlay[iid].update(readiness='blocked',readiness_label='主線驗證未通過',blockers=[str(e)])
            report['items'].append(entry)
            print(pos,iid,'PASS' if entry['passed'] else 'FAIL',entry.get('error',''),flush=True)
    finally:runtime.close()
    report['passed']=len(report['items'])==40 and all(e['passed'] for e in report['items'])
    for name,data in [('ctf-learning-overrides.json',overlay),('ctf-path-readiness.json',report)]:
        p=private/name;t=p.with_suffix('.tmp');t.write_text(json.dumps(data,ensure_ascii=False,indent=2));t.replace(p)
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--private',type=Path,default=ROOT/'data/private');p.add_argument('--offline-only',action='store_true');a=p.parse_args()
    sys.exit(0 if audit(a.private,not a.offline_only)['passed'] else 1)
