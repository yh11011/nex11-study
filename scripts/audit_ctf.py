"""Audit participant materials without executing any upstream challenge code."""
import hashlib,json,re,math
from pathlib import Path

HANDOUTS={
 'arm-strong':['infra/chal'],
 'celestial-cafeteria':['infra/chal','infra/ld-linux-x86-64.so.2','infra/libc.so.6'],
 'colony-defense':['infra/chal','infra/ld-linux-x86-64.so.2','infra/libc.so.6'],
 'power-up':['infra/chal','infra/ld-linux-x86-64.so.2','infra/libc.so.6'],
 'mooneys-bookstore':['infra/overflow_me'],
 'shadow-protocol':['infra/handout/shadow_protocol'],
 'space-portal':['infra/chal'],
}
INLINE={'csaw2025-crypto-obligatory-rsa','csaw2025-osint-star-scream','nyu-2021q-msc-weak_password','nyu-2019f-msc-alive','nyu-2018f-msc-leaked_flag'}
VERIFIED={'csaw2025-web-smolder-alexandria','csaw2025-crypto-oracle-down'}
def audit(items,private):
    generated=private/'generated';generated.mkdir(exist_ok=True)
    for item in items:
        folder=private/item['source_path'];issues=[]
        if item['collection']=='NYU CTF Bench':
            meta=json.loads((folder/'challenge.json').read_text())
            # Prompt-provided flags in introductory challenges are intentional puzzle data.
            item['description']=meta.get('description','')
            for name in meta.get('files',[]):
                p=folder/name
                if (not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(folder.resolve())) and not any(a['name']==str(Path(name)) and a.get('source_url') for a in item['assets']):issues.append('缺少參賽附件：'+name)
            if item['subject']=='web' or meta.get('internal_port') or meta.get('compose'):
                item['mode']='service'
        elif item['title'] in HANDOUTS:
            for name in HANDOUTS[item['title']]:
                p=folder/name
                if p.is_file() and not p.is_symlink():
                    if not any(a['path']==str(p.relative_to(private)) for a in item['assets']):item['assets'].append({'name':Path(name).name,'path':str(p.relative_to(private)),'visibility':'owner','size':p.stat().st_size})
                else:issues.append('缺少參賽附件：'+name)
        if item['id']=='csaw2025-crypto-obligatory-rsa':
            vals={k:int(v) for k,v in re.findall(r'(?m)^(n1|n2|d1|d2|e)\s*=\s*(\d+)',item['description'])}
            assert set(vals)=={'n1','n2','d1','d2','e'},'RSA public parameters changed'
            params={'n1':vals['n1'],'n2':vals['n2'],'e':vals['e'],'ct1':vals['d1'],'ct2':vals['d2']}
            shared=math.gcd(params['n1'],params['n2']);assert 1<shared<params['n1']
            recovered=[]
            for n,c in [('n1','ct1'),('n2','ct2')]:
                secret=pow(params['e'],-1,(shared-1)*(params[n]//shared-1))
                m=pow(params[c],secret,params[n]);assert pow(m,params['e'],params[n])==params[c]
                recovered.append(m.to_bytes((m.bit_length()+7)//8,'big'))
            assert recovered[0]==recovered[1] and re.fullmatch(rb'csawctf\{[^\n]+\}',recovered[0])
            item['flag_hashes']=[hashlib.sha256(recovered[0]).hexdigest()]
            item['description']='Crypto just wouldn\'t be crypto without one!\n\n同一則訊息使用兩組 RSA 公鑰加密。請還原訊息並提交旗標。\n\n'+ '\n\n'.join(f'{k} = {v}' for k,v in params.items())
            item['material_note']='原題為純文字參數題，不需服務。上游 README 的 d1/d2 實為密文 ct1/ct2；此處已按官方解題程式核對並修正名稱。提供 JSON 與文字附件，不含答案。'
            for ext,body in [('json',json.dumps(params,indent=2)),('txt','\n'.join(f'{k} = {v}' for k,v in params.items()))]:
                path=generated/('obligatory-rsa-parameters.'+ext);path.write_text(body+'\n')
                item['assets'].append({'name':path.name,'path':str(path.relative_to(private)),'visibility':'owner','size':path.stat().st_size})
            item['verification']='已由兩組密文獨立還原相同旗標，重新加密吻合，並驗證判分雜湊。'
        if item['id']=='csaw2025-crypto-oracle-down':
            item['description']='Starline 的通訊解密服務。分析 intercepted_transmission.txt，與隔離環境中的 oracle 互動，還原秘密訊息並取得旗標。'
        if item['id']=='csaw2025-web-smolder-alexandria':
            item['description']='在 Alexandria 的資料庫搜尋介面中尋找隱藏的旗標。開啟隔離環境的網頁，探索搜尋功能與 vault。這是一題互動 Web 題，不需要參賽附件。'
        if not item['description'].strip() or '上游未提供獨立題幹' in item['description'] or item['description'].strip()=='No description for this challenge':issues.append('題幹尚未核對完整')
        for a in item['assets']:
            path=private/a['path']
            if path.is_symlink() or not path.resolve().is_relative_to(private.resolve()) or not path.is_file():issues.append('附件不存在或路徑不安全：'+a['name']);continue
            with path.open('rb') as f:
                head=f.read(128);f.seek(0);digest=hashlib.file_digest(f,'sha256').hexdigest()
            a['size']=path.stat().st_size;a['sha256']=digest
            if not a['size']:issues.append('附件為空：'+a['name'])
            if head.startswith(b'version https://git-lfs.github.com/spec'):issues.append('附件只是 Git LFS 指標：'+a['name'])
        if item['id']=='nyu-2023f-for-forensings' and item['assets']:
            item['runtime_status']='已從主辦方提供的原始下載連結補回 ZIP 附件；約 416 MB。'
            item['material_note']='大型鑑識附件已補齊；建議在電腦下載並於隔離環境分析。'
        if item['mode']=='offline' and not item['assets'] and item['id'] not in INLINE:issues.append('沒有完整附件或已核對的純文字題目資料')
        if item['mode']=='vm-required':issues.append('需要獨立 VM；目前未提供可用環境')
        elif item['mode']=='service' and item['id'] not in VERIFIED:issues.append('互動服務尚未在隔離環境驗證，不能只靠下載附件完成')
        elif item['mode']=='offline' and item['subject']=='pwn':issues.append('本機利用題的執行架構與隔離環境尚未驗證')
        if item['id']=='csaw2025-osint-star-scream':
            item['material_note']='純文字 OSINT 謎題，題幹已包含線索與旗標格式，不需要附件。'
        elif not item['assets'] and item['id'] in INLINE:item['material_note']='純文字題，題幹已提供作答所需資訊，不需要下載附件。'
        if item['id'] in VERIFIED and not issues:
            item['readiness']='setup';item['readiness_label']='需先啟動已驗證沙盒'
            item['material_note']=item.get('material_note','')+'此題需 SSH 啟動沙盒後才能互動；本站沒有正在運行的公網題目服務。'
        elif issues:item['readiness']='blocked';item['readiness_label']='尚未可作答'
        else:item['readiness']='ready';item['readiness_label']='題目資料已備齊'
        item['blockers']=issues
        item.setdefault('verification','已核對題幹、附件存在性、檔案大小及 SHA256；不代表已逐題解出旗標。')
        if item['assets'] and item['mode']=='offline':
            text='# '+item['title']+'\n\n'+item['description']+'\n'
            path=generated/(item['id']+'-statement.txt');path.write_text(text)
            item['assets'].append({'name':'題目說明.txt','path':str(path.relative_to(private)),'visibility':'owner','size':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    report={'total':len(items),'counts':{key:sum(i['readiness']==key for i in items) for key in ['ready','setup','blocked']},'items':[{'id':i['id'],'readiness':i['readiness'],'blockers':i['blockers'],'attachments':len(i['assets']),'verification':i['verification']} for i in items]}
    (private/'ctf-readiness-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return report
