"""Recover the missing official participant archive; never extract or execute it."""
import requests,bs4,hashlib,json,zipfile
from pathlib import Path
from urllib.parse import urlparse
root=Path(__file__).resolve().parents[1]/'data/private';target=root/'recovered/forensings.zip';target.parent.mkdir(exist_ok=True)
url='https://drive.google.com/uc?export=download&id=1ir5S2c42ACzXLma8j69RvrHOBNo_2ILg'
session=requests.Session();page=session.get(url,timeout=30);page.raise_for_status();s=bs4.BeautifulSoup(page.text,'html.parser');f=s.find('form')
assert f and urlparse(f['action']).hostname=='drive.usercontent.google.com'
params={i['name']:i.get('value','') for i in f.select('input[name]')}
r=session.get(f['action'],params=params,timeout=60,stream=True);r.raise_for_status()
assert int(r.headers.get('Content-Length',0))<600*1024*1024
size=0;h=hashlib.sha256()
with target.with_suffix('.part').open('wb') as out:
 for chunk in r.iter_content(1024*1024):
  if size==0:assert chunk.startswith(b'PK'),'Not a ZIP'
  size+=len(chunk);assert size<600*1024*1024
  out.write(chunk);h.update(chunk)
part=target.with_suffix('.part')
with zipfile.ZipFile(part) as z:print('ZIP directory verified; entries:',len(z.infolist()))
assert h.hexdigest()=='d7754455afabf7d9778022a4f963e1e0ba81f9a003323458a52e33eb33268d89','Upstream archive changed; review before importing'
part.replace(target)
(root/'recovered/forensings-source.json').write_text(json.dumps({'source_url':'https://github.com/osirislab/CSAW-CTF-2023-Finals/blob/main/forensics/forensings/link_to_the_zip_file.txt','download_url':url,'sha256':h.hexdigest(),'bytes':size},indent=2))
print('Recovered archive:',size,'bytes; SHA256:',h.hexdigest())
