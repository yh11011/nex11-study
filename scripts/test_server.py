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
import app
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
