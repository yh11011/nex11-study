"""Isolated browser-test server. Never used by the production systemd unit."""
import os
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
TEST_DIR=tempfile.TemporaryDirectory(prefix='study-e2e-')
os.environ['STUDY_DB']=str(Path(TEST_DIR.name)/'study.db')
os.environ['JWT_SECRET_KEY']='study-e2e-only-not-production'
# Read-only inputs are hardlinked into an isolated library. New reinforcement
# materials are created only here; production notes/progress/fixtures are untouched.
import json,shutil
SOURCE_PRIVATE=Path(__file__).resolve().parents[1]/'data/private'
TERM_SOURCE=Path(os.environ.get('STUDY_TEST_TERM_DIR',str(SOURCE_PRIVATE)))
ISOLATED_PRIVATE=Path(TEST_DIR.name)/'private';ISOLATED_PRIVATE.mkdir()
def fixture_link(relative,source_root=SOURCE_PRIVATE):
    source=source_root/relative;target=ISOLATED_PRIVATE/relative
    if not source.is_file() or target.exists():return
    target.parent.mkdir(parents=True,exist_ok=True)
    os.link(source,target)
for name in ('ctf.json','gsat.json','term.json','ctf-learning-overrides.json','ctf-service-verification.json','ctf-path-readiness.json'):
    source_root=TERM_SOURCE if name=='term.json' else SOURCE_PRIVATE
    fixture_link(name,source_root)
    if name in ('ctf.json','gsat.json','term.json') and (source_root/name).exists():
        for item in json.loads((source_root/name).read_text()):
            for asset in item.get('assets',[]):fixture_link(asset['path'],source_root)
            if item.get('question_index'):fixture_link(item['question_index'],source_root)
for manifest in (SOURCE_PRIVATE/'education').glob('*/manifest.json'):
    if '-practice-' in manifest.parent.name:continue
    item=json.loads(manifest.read_text());fixture_link(str(manifest.relative_to(SOURCE_PRIVATE)))
    fixture_link(str(manifest.parent.relative_to(SOURCE_PRIVATE)/'service.json'))
    for asset in item['assets']:fixture_link(asset['path'])
os.environ['STUDY_LIBRARY_DIR']=str(ISOLATED_PRIVATE)

import app
# APCS browser fixtures use a deterministic fake runner, never Docker or production data.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tests'))
from test_apcs import fixture_bank
from apcs import import_bank
from apcs_worker import process_one
import threading
with app.db() as c:
    import_bank(c, fixture_bank(), ISOLATED_PRIVATE)
class BrowserApcsRunner:
    image='test-only-python-fixture'
    def run(self,code,stdin,*args,**kwargs):
        return {'verdict':'OK','stdout':str(sum(map(int,stdin.split()))) if code.strip()=='print(sum(map(int, input().split())))' else '0', 'stderr':'','seconds':0.01}
def apcs_test_worker():
    while True:
        try: process_one(app.DB_PATH, BrowserApcsRunner())
        except Exception: pass  # test server shutdown can remove its temporary directory
        time.sleep(0.2)
threading.Thread(target=apcs_test_worker,daemon=True).start()
from jose import jwt
from fastapi import HTTPException
app.app.router.routes=[r for r in app.app.router.routes if r.path!='/study/api/login']
@app.app.post('/study/api/login')
def mock_login(body:app.Login):
    if body.password!='study-test-password':raise HTTPException(401,'帳號或密碼錯誤')
    if body.username_or_email=='yh-test': sub='1'
    elif body.username_or_email=='student': sub='88801'
    else: sub=str(88800 + (abs(hash(body.username_or_email)) % 100000) + 10)
    return {'access_token':jwt.encode({'sub':sub,'exp':int(time.time())+3600},os.environ['JWT_SECRET_KEY'],algorithm='HS256')}
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app.app,host='127.0.0.1',port=8161)
