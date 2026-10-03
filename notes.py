"""Owner-only Markdown editing using GitHub Contents API optimistic concurrency."""
import base64,json,subprocess
from pathlib import PurePosixPath
from urllib.parse import quote
from fastapi import Depends,HTTPException
from pydantic import BaseModel,Field
class NoteWrite(BaseModel):
    content:str=Field(max_length=200000)
    sha:str|None=Field(default=None,max_length=64,pattern=r'^[a-f0-9]{40,64}$')
def github(endpoint,method='GET',payload=None):
    args=['/usr/bin/gh','api',endpoint,'--method',method,'-H','Accept: application/vnd.github+json']
    if payload is not None:args+=['--input','-']
    try:r=subprocess.run(args,input=json.dumps(payload) if payload is not None else None,text=True,capture_output=True,timeout=30)
    except (subprocess.TimeoutExpired,OSError):raise HTTPException(503,'GitHub 暫時無法連線，請保留本機草稿後重試')
    if r.returncode:
        if 'HTTP 409' in r.stderr or 'HTTP 422' in r.stderr:raise HTTPException(409,'GitHub 版本已變更或檔名已存在；請讀取最新版本後合併，草稿已保留')
        if 'HTTP 404' in r.stderr:raise HTTPException(404,'找不到筆記')
        raise HTTPException(503,'GitHub 同步失敗，請稍後重試；本機草稿仍保留')
    return json.loads(r.stdout)
def install(app,user,root):
    def settings(uid):
        p=root/'data/private/notes-config.json'
        if not p.exists():raise HTTPException(503,'筆記同步目錄尚未設定')
        cfg=json.loads(p.read_text())
        if uid!=cfg['owner_user_id']:raise HTTPException(403,'此 Vault 僅供擁有者使用')
        return cfg
    def endpoint(cfg,path=''):
        return 'repos/'+cfg['repo']+'/contents/'+quote(cfg['folder'].strip('/')+('/'+path if path else ''),safe='/')
    def valid(path):
        p=PurePosixPath(path)
        if not path or '/' in path or path.startswith('/') or '\\' in path or any(s in ('','..','.') or s.startswith('.') for s in path.split('/')) or not path.endswith('.md') or len(path)>220 or any(ord(c)<32 for c in path):raise HTTPException(422,'請使用一般 Markdown 檔名（.md），不可含隱藏目錄或上層路徑')
        return str(p)
    @app.get('/study/api/notes')
    def listing(uid=Depends(user)):
        cfg=settings(uid)
        try:rows=github(endpoint(cfg)+'?ref='+quote(cfg['branch'],safe=''))
        except HTTPException as e:
            if e.status_code!=404:raise
            rows=[]
        return {'repo':cfg['repo'],'folder':cfg['folder'],'branch':cfg['branch'],'files':[{'name':r['name'],'sha':r['sha']} for r in rows if r['type']=='file' and r['name'].endswith('.md')]}
    @app.get('/study/api/notes/{path:path}')
    def read(path:str,uid=Depends(user)):
        cfg=settings(uid);path=valid(path);r=github(endpoint(cfg,path)+'?ref='+quote(cfg['branch'],safe=''))
        if not isinstance(r,dict) or r.get('type')!='file' or r.get('encoding')!='base64' or r.get('size',0)>200000:raise HTTPException(422,'此檔案無法由網頁編輯')
        try:content=base64.b64decode(r['content']).decode('utf-8')
        except (ValueError,UnicodeError):raise HTTPException(422,'筆記必須是 UTF-8 文字')
        return {'name':path,'content':content,'sha':r['sha']}
    @app.put('/study/api/notes/{path:path}')
    def write(path:str,body:NoteWrite,uid=Depends(user)):
        cfg=settings(uid);path=valid(path)
        payload={'message':'Study notes: '+path,'content':base64.b64encode(body.content.encode()).decode(),'branch':cfg['branch']}
        if body.sha:payload['sha']=body.sha
        r=github(endpoint(cfg,path),'PUT',payload)
        return {'name':path,'sha':r['content']['sha'],'commit':r['commit']['sha'],'synced':True}

    return {'listing':listing,'read':read}
