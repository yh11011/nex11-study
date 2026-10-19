"""Read restored private fixtures; all learning attempts use pytest's isolated DB."""
import hashlib,json,re
from pathlib import Path
from test_api import client,auth
from ctf_path import ROWS
from ctf_education import load

def test_restored_path_readiness_and_all_graders(client):
    private=client.app_module.ROOT/'data/private'
    overlay=json.loads((private/'ctf-learning-overrides.json').read_text())
    items={i['id']:dict(i,**overlay.get(i['id'],{})) for i in json.loads((private/'ctf.json').read_text())}
    items.update({i['id']:i for i in load(private)})
    nodes=client.get('/study/api/ctf/path',headers=auth('1')).json()['nodes']
    assert [n['item']['id'] for n in nodes]==[r[1] for r in ROWS]
    assert all(n['item']['readiness']=='ready' for n in nodes)
    for _,iid,_ in ROWS:
        item=items[iid]
        flags=re.findall(r'(?:flag|csawctf|study|CSAW|FLAG)\{[^}\n]+\}',item['solution'])
        p=private/item['source_path']/'challenge.json'
        if p.exists():
            raw=json.loads(p.read_text()).get('flag')
            if isinstance(raw,str):flags.append(raw)
        expected=next(f for f in flags if hashlib.sha256(f.encode()).hexdigest() in item['flag_hashes'])
        assert client.post('/study/api/library/'+iid+'/flag',headers=auth('1'),json={'flag':expected}).json()['correct'],iid
        state=client.get('/study/api/library/'+iid,headers=auth('1')).json()
        assert state['learning']['status']=='solved'
        assert state['learning']['completed'] and state['learning_card']
    report=json.loads((private/'ctf-path-readiness.json').read_text())
    assert report['passed'] and len(report['items'])==40
    services=[entry for entry in report['items'] if entry.get('start')]
    assert len(services)==13
    assert all(e['healthcheck'] and e['reset'] and e['runtime_fingerprint'] for e in services)
