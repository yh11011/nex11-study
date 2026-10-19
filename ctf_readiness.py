"""Fail-closed readiness for curriculum items, bound to local fixtures and launcher."""
import hashlib,json
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parent
@lru_cache(maxsize=512)
def digest(path,mtime,size):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def file_digest(path):
    stat=path.stat();return digest(str(path),stat.st_mtime_ns,stat.st_size)
def runtime_fingerprint(private,iid):
    results=json.loads((private/'ctf-service-verification.json').read_text())
    base=iid.split('-practice-',1)[0]
    body=json.dumps(results.get(base),sort_keys=True).encode()
    for p in (ROOT/'sandbox/run_verified.py',ROOT/'sandbox/education_service.py'):body+=p.read_bytes()
    return hashlib.sha256(body).hexdigest()
def check(item,private):
    if not item.get('path_position') and not item.get('reinforcement_of'):return
    issues=[]
    for a in item['assets']:
        p=private/a['path']
        if p.is_symlink() or not p.resolve().is_relative_to(private.resolve()) or not p.is_file():issues.append('附件不存在或不安全：'+a['name'])
        elif file_digest(p)!=a.get('sha256'):issues.append('附件 SHA256 不符：'+a['name'])
    if not item.get('description','').strip() or not item.get('flag_hashes'):issues.append('缺少完整題面或 grader')
    if item['mode']=='offline' and not item['assets']:issues.append('離線附件缺失')
    if item['mode']=='service':
        if item['id'].startswith('edu-'):
            fixture=private/item['source_path']/'service.json'
            if not fixture.is_file() or fixture.is_symlink():issues.append('本機服務 fixture 缺失')
            elif item.get('service_fixture_sha256') and file_digest(fixture)!=item['service_fixture_sha256']:issues.append('本機服務 fixture SHA256 不符')
        try:
            report=json.loads((private/'ctf-path-readiness.json').read_text())
            base=item.get('reinforcement_of',item['id'])
            proof=next(e for e in report['items'] if e['id']==base)
            if not proof['passed'] or proof.get('runtime_fingerprint')!=runtime_fingerprint(private,item['id']):issues.append('固定映像與啟動／重置驗證證據需要更新')
        except (OSError,ValueError,KeyError,StopIteration):issues.append('缺少啟動／重置驗證證據')
    if issues:item.update(readiness='blocked',readiness_label='主線檢查未通過',blockers=issues)
