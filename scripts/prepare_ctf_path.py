#!/usr/bin/env python3
"""Build additive private curriculum materials without reimporting original content."""
import argparse,ast,hashlib,json,re,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ctf_path import ROWS,curriculum,enrich
from ctf_education import IDS,load,generate,SERVICES
ROOT=Path(__file__).resolve().parents[1]

def prepare(private):
    items={i['id']:i for i in json.loads((private/'ctf.json').read_text())}
    results=json.loads((private/'ctf-service-verification.json').read_text())
    for iid in IDS:
        if not (private/'education'/iid/'manifest.json').exists():generate(private,iid)
    import subprocess
    digest=json.loads(subprocess.check_output(['docker','image','inspect','study-ctf-tools:1'],text=True))[0]['Id']
    for item in load(private):
        if item['id'] not in SERVICES:continue
        folder=private/item['source_path']
        results[item['id']]={'status':'verified','kind':'compose','target':'challenge','runtime':'runsc','port':8080,
          'services':[{'name':'challenge','image':'study-ctf-tools:1','digest':digest,'platform':'linux/arm64','environment':{},
          'command':['python3','/education_service.py'],'volumes':[
            {'source':str(folder.resolve()),'target':'/challenge'},
            {'source':str((ROOT/'sandbox/education_service.py').resolve()),'target':'/education_service.py'}]}]}
    # Preserve original binaries; run socket wrappers directly as their existing users.
    # Dropping capabilities prevents upstream su= wrappers from changing UID.
    for iid,user,port,binary in [
        ('nyu-2016q-pwn-warmup','warmup',8000,'/home/warmup/warmup'),
        ('nyu-2023q-pwn-puffin','puffin',31140,'/home/puffin/puffin'),
        ('nyu-2023q-pwn-target_practice','target_practice',31138,'/home/target_practice/target_practice')]:
        results[iid]['user']=user
        results[iid]['command']=['socat','-T60',f'TCP-LISTEN:{port},reuseaddr,fork','EXEC:'+binary]
    # Repair gradebook's local admin bot configuration, keeping its original application logic.
    iid='csaw2025-web-gradebook';grade=items[iid];folder=private/grade['source_path']
    code=(folder/'infra/app/app.py').read_text()
    match=re.search(r'csawctf\{[^}\n]+\}',code)
    assert match,'Missing original gradebook flag'
    grade_hash=hashlib.sha256(match[0].encode()).hexdigest()
    # Sign only fictional challenge sessions, using the challenge's own published fixture key.
    from itsdangerous import URLSafeTimedSerializer
    import hashlib as h
    secret=next(n.value.value for n in ast.walk(ast.parse(code)) if isinstance(n,ast.Assign) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and any(isinstance(t,ast.Attribute) and t.attr=='secret_key' for t in n.targets))
    cookie=URLSafeTimedSerializer(secret,salt='cookie-session',signer_kwargs={'key_derivation':'hmac','digest_method':h.sha1}).dumps({'user_id':'fc23dcd0-52aa-4f8e-bd65-71152de04d52','user_type':'teacher'})
    bot=next(s for s in results[iid]['services'] if s['name']=='admin_bot')
    bot['environment'].update(DOMAIN='app',SESSION_COOKIE=cookie)
    bot['session_fixture']={'secret':secret,'data':{'user_id':'fc23dcd0-52aa-4f8e-bd65-71152de04d52','user_type':'teacher'}}
    results[iid]['extra_ports']={'admin_bot':4444}
    overrides={}
    for pos,(_,iid,_) in enumerate(ROWS,1):
        if iid in IDS:continue
        original=items[iid];meta=curriculum({},pos)
        if iid=='nyu-2013q-msc-networking_1':meta['description']='分析附件 networking.pcap，從本機封包紀錄辨識協定、追蹤資料並找出旗標。不需連線到封包中的任何位址。'
        if iid=='csaw2025-web-orion-override':
            meta['description']='虛構太空任務控制介面提供登入頁、一般儀表板與受限管理操作。觀察頁面連結、HTTP 參數與 session 邊界，找出參數解析的不一致；只操作本機隔離服務，依頁面線索取得驗證旗標。'
            meta['expected_flag_format']='csawctf{…}'
        if iid=='csaw2025-web-gradebook':
            meta['flag_hashes']=[grade_hash]
            meta['description']=original['description']+'\n\n本機環境包含 app 與教師 bot。首頁建立虛構練習帳號；將五科成績改為 A 後，原題 /check-grades 會顯示旗標。bot 使用另外顯示的 localhost 埠；其訪問目標只填隔離網路 http://app:4747/ 下的頁面。'
            # Check actual route below; avoid an invented endpoint in the prompt.
            route=re.search(r"@app.route\('([^']+)'[^\n]*\)\s*\ndef [^\n]+\n(?:(?!@app.route)[\s\S])*?student_letter_grades",code)
            if route:meta['description']=meta['description'].replace('/check-grades',route[1])
        meta['solution']=meta['hints'][2]+'\n\n'+original.get('solution','')
        if iid=='csaw2025-web-gradebook':meta['solution']+='\n\n先建立虛構學生帳號並記下五科識別碼；追蹤 feedback 到教師瀏覽器的輸出處理，以及 grade-change 的 CSRF 驗證；在隔離教師 session 中驗證各科更新，最後讀取原題成績檢查路由。\n教師旗標：'+match[0]
        # Remain fail closed until the full start/reset/grader audit succeeds.
        if original['mode']=='service':
            meta.update(readiness='setup',readiness_label='等待主線啟動／重置驗證',blockers=['尚未完成主線 readiness audit'])
        enriched=enrich(dict(meta,id=iid),private/original['source_path'])
        enriched.pop('id')
        if iid=='csaw2025-web-orion-override':enriched['solution']+='\n教師旗標：'+(private/original['source_path']/'infra/flag.txt').read_text().strip()
        overrides[iid]=enriched
    def atomic(path,data):
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));tmp.replace(path)
    atomic(private/'ctf-service-verification.json',results)
    atomic(private/'ctf-learning-overrides.json',overrides)
    return {'nodes':40,'new':12,'original':28}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--private',type=Path,default=ROOT/'data/private');a=p.parse_args();print(json.dumps(prepare(a.private)))
