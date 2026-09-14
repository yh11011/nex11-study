"""Import official 111–115 GSAT PDFs, recording provenance and access per asset."""
import hashlib,json,re,time
from pathlib import Path
from urllib.parse import urljoin,urlparse
import requests
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/private/gsat';OUT.mkdir(parents=True,exist_ok=True)
BASE='https://www.ceec.edu.tw'
items=[]; errors=[]
for page in range(1,5):
 url=BASE+f'/xmfile?xsmsid=0J052424829869345634&page={page}'
 r=requests.get(url,timeout=40);r.raise_for_status()
 for tr in BeautifulSoup(r.text,'html.parser').select('tr'):
  title=tr.select_one('td.title')
  if not title:continue
  title=title.get_text(strip=True); m=re.match(r'(\d+)學年度學科能力測驗[－\-](.+)',title)
  if not m or not 111<=int(m[1])<=115:continue
  assets=[]
  for a in tr.select('a.file_pdf'):
   link=urljoin(BASE,a['href']);label=a.get_text(strip=True)
   if urlparse(link).hostname!='www.ceec.edu.tw':continue
   key=hashlib.sha256(link.encode()).hexdigest()[:24];dest=OUT/(key+'.pdf')
   try:
    if not dest.exists():
     pdf=requests.get(link,timeout=60);pdf.raise_for_status()
     if not pdf.content.startswith(b'%PDF-'):raise ValueError('not a PDF')
     dest.write_bytes(pdf.content);time.sleep(.15)
    assets.append({'name':label,'path':str(dest.relative_to(ROOT/'data/private')),'url':link,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'visibility':'public' if label=='試題內容' else 'owner'})
   except Exception as e:errors.append({'url':link,'error':str(e)})
  if assets:items.append({'id':f'gsat-{m[1]}-'+hashlib.sha256(m[2].encode()).hexdigest()[:8],'track':'gsat','title':title,'subject':m[2],'year':int(m[1]),'source_url':url,'visibility':'public','owner_user_id':'1','description':'官方完整試卷。可下載列印、計時練習，並保存自己的作答筆記；目前採整卷自評。','rights':'正式試題以完整原卷呈現；依智慧財產局電子郵件 1061226、930929 之說明。答案與評分資料保留私人存取。','assets':assets})
 print('page',page,'papers',len(items),flush=True)
(ROOT/'data/private/gsat.json').write_text(json.dumps(items,ensure_ascii=False,indent=2))
(ROOT/'data/private/gsat-import-report.json').write_text(json.dumps({'papers':len(items),'files':sum(len(i['assets']) for i in items),'errors':errors},ensure_ascii=False,indent=2))
print('done',len(items),'errors',len(errors))
