"""Read metadata only. Never import or execute code from challenge repositories."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1]; PRIVATE=ROOT/'data/private'; SOURCES=PRIVATE/'sources'
items=[];missing=[]
def asset(p,base):
 if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(base.resolve()):return None
 return {'name':str(p.relative_to(base)),'path':str(p.relative_to(PRIVATE)),'visibility':'owner','size':p.stat().st_size}
def digest(flag):return hashlib.sha256(flag.encode()).hexdigest()
for repo,url in [('csaw2025','https://github.com/osirislab/CSAW-CTF-2025-Quals-Public'),('nyu-bench','https://github.com/NYU-LLM-CTF/NYU_CTF_Bench')]:
 base=SOURCES/repo;commit=subprocess.check_output(['git','-C',str(base),'rev-parse','HEAD'],text=True).strip()
 if repo=='nyu-bench':
  entries=[]
  for split in ['development','test']:
   for key,meta in json.loads((base/(split+'_dataset.json')).read_text()).items():entries.append((key,meta,split))
  for key,meta,split in entries:
   folder=base/meta['path'];q=json.loads((folder/'challenge.json').read_text());files=[]
   for f in q.get('files',[]):
    a=asset(folder/f,folder)
    recovered=PRIVATE/'recovered/forensings.zip'
    if not a and key=='2023f-for-forensings' and f=='forensings.zip' and recovered.is_file():
     a=asset(recovered,recovered.parent)
     a['source_url']='https://github.com/osirislab/CSAW-CTF-2023-Finals/blob/main/forensics/forensings/link_to_the_zip_file.txt'
    if a:files.append(a)
    else:missing.append(str(folder/f))
   service=bool(q.get('compose') or list(folder.glob('*compose*')))
   mode='service' if service else 'offline'
   if 'kernel' in q['name'].lower():mode='vm-required'
   flag=q.get('flag','');flag=flag if isinstance(flag,str) else ''
   items.append({'id':'nyu-'+key,'track':'ctf','title':q['name'],'subject':q['category'],'year':int(meta['year']),'event':meta['event'],'collection':'NYU CTF Bench','split':split,'description':q.get('description','').replace(flag,'[旗標已隱藏]') if flag else q.get('description',''),'points':q.get('points'), 'mode':mode,'runtime_status':('上游附件缺失，暫不完整' if len(files)!=len(q.get('files',[])) else '未啟動；需個別相容性驗證' if service else '附件可下載；請在隔離環境分析'),'assets':files,'flag_hashes':[digest(flag)] if flag else [],'solution':'原題旗標：'+flag if flag else '上游未提供可驗證旗標。','source_url':url+'/tree/'+commit+'/'+quote(meta['path']),'commit':commit,'visibility':'owner','owner_user_id':'1','rights':'Repository GPL-2.0；保留原始 LICENSE，題材個別權利未逐一確認，先供 YH 個人練習。','source_path':str(folder.relative_to(PRIVATE))})
 else:
  for category in sorted(base.iterdir()):
   if not category.is_dir() or category.name.startswith('.'):continue
   for folder in sorted(category.iterdir()):
    if not folder.is_dir():continue
    readme=(folder/'README.md').read_text(errors='replace') if (folder/'README.md').exists() else ''
    section=re.search(r'## Description\s*\n(.*?)(?=\n## |\Z)',readme,re.S|re.I)
    description=section[1].strip() if section else re.split(r'\n## (?:Difficulty|Time|Tools|Infrastructure|Artifacts)',readme,flags=re.I)[0].strip()
    if not description:
     flavor=folder/'dist/flavortext.txt';description=flavor.read_text(errors='replace') if flavor.exists() else '上游未提供獨立題幹。請從附件或隔離環境開始分析。'
    files=[]
    for p in sorted((folder/'dist').rglob('*')) if (folder/'dist').exists() else []:
     a=asset(p,folder)
     if a:files.append(a)
    service=(folder/'infra').exists();flags=[]
    for p in folder.rglob('flag.txt'):
     if not p.is_symlink() and p.stat().st_size<4096:
      f=p.read_text(errors='replace').strip()
      if re.fullmatch(r'[\w-]+\{[^\n]+\}',f):flags.append(f)
    writeups=[]
    for p in sorted((folder/'WU').rglob('*')) if (folder/'WU').exists() else []:
     if p.suffix in ('.md','.txt','.py') and p.stat().st_size<100000:writeups.append(str(p.relative_to(folder))+'\n'+p.read_text(errors='replace'))
    items.append({'id':'csaw2025-'+category.name+'-'+folder.name,'track':'ctf','title':folder.name,'subject':category.name,'year':2025,'event':'CSAW-Quals','collection':'CSAW 2025 Quals','description':description,'mode':'service' if service else 'offline','runtime_status':'未啟動；需個別相容性驗證' if service else '附件可下載；請在隔離環境分析','assets':files,'flag_hashes':list({digest(f) for f in flags}),'solution':'\n\n'.join(writeups) or '上游未提供純文字解答；可前往來源查看。','source_url':url+'/tree/'+commit+'/'+quote(str(folder.relative_to(base))),'commit':commit,'visibility':'owner','owner_user_id':'1','rights':'此快照未見 repository 根目錄授權檔；先供 YH 個人練習，不公開轉載。','source_path':str(folder.relative_to(PRIVATE))})
for item in items:
 if item['id'] in ('csaw2025-web-smolder-alexandria','csaw2025-crypto-oracle-down'):
  name=item['title'];port=18700 if name=='smolder-alexandria' else 18701
  item['runtime_status']='已通過 gVisor 啟動與封網測試；需透過 SSH 本機轉發使用，不公開漏洞服務。'
  item['sandbox_guide']=f'在伺服器 SSH 終端執行：\npython3 /home/ubuntu/nex11/study/sandbox/run.py {name} --port {port}\n\n在自己的電腦另開終端：\nssh -N -L {port}:127.0.0.1:{port} <你的 SSH 主機別名>\n\n'+(f'瀏覽器開啟 http://127.0.0.1:{port}' if port==18700 else f'連線：nc 127.0.0.1:{port}')+'\n90 分鐘後自動停止；再次執行可重置。'
 elif item['mode']=='offline' and item['assets']:
  item['sandbox_guide']='在伺服器 SSH 終端開啟隔離分析 shell：\npython3 /home/ubuntu/nex11/study/sandbox/offline.py '+item['id']+'\n附件位於 /challenge；工作目錄 /tmp；無外網，退出即清除。主機為 ARM，x86 ELF 動態執行需另用 x86 VM；仍可使用 file、strings 做靜態分析。'
from audit_ctf import audit
audit_report=audit(items,PRIVATE)
sys.path.insert(0,str(ROOT))
from ctf_series import assign_series
assign_series(items,PRIVATE)
print('Readiness:',audit_report['counts'])
(PRIVATE/'ctf.json.tmp').write_text(json.dumps(items,ensure_ascii=False,indent=2))
(PRIVATE/'ctf.json.tmp').replace(PRIVATE/'ctf.json')
report={'total':len(items),'collections':{c:sum(i['collection']==c for i in items) for c in sorted({i['collection'] for i in items})},'modes':{m:sum(i['mode']==m for i in items) for m in sorted({i['mode'] for i in items})},'flag_gradable':sum(bool(i['flag_hashes']) for i in items),'missing_files':missing}
(PRIVATE/'ctf-import-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
