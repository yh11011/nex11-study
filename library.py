"""Learning library. Explicit asset allowlists and owner checks at every boundary."""
import hashlib,hmac,json,time
from pathlib import Path
from typing import Literal
from fastapi import Depends,Header,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from jose import jwt

class ProgressValues(BaseModel):
    status: Literal['new','working','done']='working'
    note: str=Field(default='',max_length=20000)
    minutes: int=Field(default=0,ge=0,le=100000)
class Progress(ProgressValues):
    base: ProgressValues | None = None
class Flag(BaseModel):
    flag: str=Field(min_length=1,max_length=2000)

def install(app,db,user,root):
    private=root/'data/private'
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS study_roles(user_id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role='admin'), created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS library_progress(user_id TEXT NOT NULL,item_id TEXT NOT NULL,status TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',minutes INTEGER NOT NULL DEFAULT 0,solved INTEGER NOT NULL DEFAULT 0,revealed INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL,PRIMARY KEY(user_id,item_id));
        ''')
    def optional(authorization: str=Header(default='')):
        return user(authorization) if authorization else None
    def all_items():
        result=[]
        for name in ['gsat','ctf']:
            p=private/(name+'.json')
            if p.exists():result.extend(json.loads(p.read_text()))
        return result
    def allowed(item,uid):return item.get('visibility')=='public' or uid==item.get('owner_user_id')
    def get(iid,uid):
        item=next((i for i in all_items() if i['id']==iid),None)
        if not item or not allowed(item,uid):raise HTTPException(404,'找不到資料或無存取權限')
        return item
    def asset_allowed(item,a,uid):return a.get('visibility')=='public' or uid==item.get('owner_user_id')
    def safe(item,uid):
        out={k:v for k,v in item.items() if k not in ['flag_hashes','solution','source_path','assets','owner_user_id']}
        out['assets']=[{'index':n,'name':a['name'],'size':a.get('size'),'visibility':a['visibility']} for n,a in enumerate(item['assets']) if asset_allowed(item,a,uid)]
        out['can_grade']=bool(item.get('flag_hashes'))
        if uid:
            with db() as c:
                p=c.execute('SELECT status,note,minutes,solved,revealed,updated FROM library_progress WHERE user_id=? AND item_id=?',(uid,item['id'])).fetchone()
                out['progress']=dict(p) if p else None
        return out
    @app.get('/study/api/access')
    def access(uid=Depends(optional)):
        items=all_items()
        return {'authenticated':uid is not None,'gsat':bool(uid and any(i['track']=='gsat' and allowed(i,uid) for i in items)), 'ctf':bool(uid and any(i['track']=='ctf' and allowed(i,uid) for i in items))}
    @app.get('/study/api/me')
    def me(uid=Depends(user),authorization:str=Header(default='')):
        with db() as c:r=c.execute('SELECT role FROM study_roles WHERE user_id=?',(uid,)).fetchone()
        claims=jwt.get_unverified_claims(authorization[7:]) # user dependency already verified this token
        role=r['role'] if r else claims.get('role', 'guest' if uid.startswith('guest_') else 'student')
        username=claims.get('username') or claims.get('display_name') or ('訪客' if uid.startswith('guest_') else uid)
        return {'id':uid,'role':role,'username':username}
    @app.get('/study/api/library')
    def listing(track:Literal['gsat','ctf']='gsat',uid=Depends(user)):
        return [safe(i,uid) for i in all_items() if i['track']==track and allowed(i,uid)]
    @app.get('/study/api/library/{iid}')
    def detail(iid:str,uid=Depends(user)):return safe(get(iid,uid),uid)
    @app.get('/study/api/library/{iid}/files/{index}')
    def download(iid:str,index:int,uid=Depends(user)):
        item=get(iid,uid)
        if index<0 or index>=len(item['assets']):raise HTTPException(404)
        a=item['assets'][index]
        if not asset_allowed(item,a,uid):raise HTTPException(404)
        path=(private/a['path']).resolve()
        if not path.is_relative_to(private.resolve()) or not path.is_file():raise HTTPException(404)
        return FileResponse(path,filename=Path(a['name']).name+('.pdf' if path.suffix=='.pdf' and not a['name'].endswith('.pdf') else ''),media_type='application/pdf' if path.suffix=='.pdf' else 'application/octet-stream',headers={'Cache-Control':'no-store','Content-Security-Policy':"sandbox; default-src 'none'"})
    def ensure(c,uid,iid):
        c.execute("INSERT OR IGNORE INTO library_progress(user_id,item_id,status,updated) VALUES(?,?,'new',?)",(uid,iid,time.time()))
    @app.put('/study/api/library/{iid}/progress')
    def save(iid:str,body:Progress,uid=Depends(user)):
        get(iid,uid)
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            current=c.execute('SELECT status,note,minutes FROM library_progress WHERE user_id=? AND item_id=?',(uid,iid)).fetchone()
            values=body.model_dump(exclude={'base'})
            if 'base' in body.model_fields_set:
                actual=dict(current) if current else None
                # Flag attempts and solution views can create an empty progress
                # row without changing the user's editable progress fields.
                empty={'status':'new','note':'','minutes':0}
                expected=body.base.model_dump() if body.base else None
                matches=actual==expected or (expected is None and actual==empty)
                if not matches:
                    if actual==values:return {'saved':True}
                    raise HTTPException(409,'進度已在另一個頁面更新，請比較後選擇要保留的內容。')
            ensure(c,uid,iid)
            c.execute('UPDATE library_progress SET status=?,note=?,minutes=?,updated=? WHERE user_id=? AND item_id=?',(body.status,body.note,body.minutes,time.time(),uid,iid))
        return {'saved':True}
    @app.post('/study/api/library/{iid}/flag')
    def submit(iid:str,body:Flag,uid=Depends(user)):
        item=get(iid,uid)
        if item.get('readiness')=='blocked':raise HTTPException(409,'這題尚未具備完整作答條件，請先查看缺漏說明')
        hashes=item.get('flag_hashes',[])
        if not hashes:raise HTTPException(422,'這題沒有可靠的參考旗標，請用筆記自評')
        correct=any(hmac.compare_digest(hashlib.sha256(body.flag.strip().encode()).hexdigest(),h) for h in hashes)
        with db() as c:
            ensure(c,uid,iid)
            if correct:c.execute("UPDATE library_progress SET solved=1,status='done',updated=? WHERE user_id=? AND item_id=?",(time.time(),uid,iid))
        return {'correct':correct}
    @app.post('/study/api/library/{iid}/solution')
    def solution(iid:str,uid=Depends(user)):
        item=get(iid,uid)
        if item['track']!='ctf':raise HTTPException(404)
        with db() as c:
            ensure(c,uid,iid);c.execute('UPDATE library_progress SET revealed=1,updated=? WHERE user_id=? AND item_id=?',(time.time(),uid,iid))
        return {'solution':item.get('solution','沒有解答')}

    return {'listing':listing,'get':get,'safe':safe,'asset_allowed':asset_allowed}
