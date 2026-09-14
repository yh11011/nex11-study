#!/usr/bin/env python3
"""Open an offline gVisor analysis shell with only allowlisted participant assets."""
import argparse,json,shutil,subprocess,tempfile,uuid
from pathlib import Path
root=Path(__file__).resolve().parents[1];private=root/'data/private'
p=argparse.ArgumentParser();p.add_argument('item_id');a=p.parse_args()
item=next((i for i in json.loads((private/'ctf.json').read_text()) if i['id']==a.item_id),None)
if not item or not item['assets']:raise SystemExit('No participant attachments for this item')
name='study-offline-'+uuid.uuid4().hex[:12]
with tempfile.TemporaryDirectory(prefix='study-offline-') as tmp:
 folder=Path(tmp);folder.chmod(0o755)
 for asset in item['assets']:
  src=(private/asset['path']).resolve();dest=folder/asset['name']
  if not src.is_relative_to(private.resolve()) or not dest.resolve().is_relative_to(folder.resolve()):raise SystemExit('Unsafe attachment path')
  dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest);dest.chmod(0o644)
 args=['docker','run','--rm','-it','--name',name,'--runtime=runsc','--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--memory=512m','--cpus=1','--pids-limit=64','--user=65534:65534','--tmpfs','/tmp:rw,nosuid,size=128m','--mount',f'type=bind,src={folder},dst=/challenge,readonly','--workdir=/tmp','study-ctf-tools:1','bash']
 print('Participant files: /challenge (read-only). Work in /tmp. No external network. 90 minute limit.')
 try:subprocess.run(args,timeout=5400)
 finally:subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
