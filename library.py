"""Learning library. Explicit asset allowlists and owner checks at every boundary."""
import hashlib,hmac,json,time,os
from pathlib import Path
from typing import Literal
from fastapi import Depends,Header,HTTPException,Query
from fastapi.responses import FileResponse,Response
from functools import lru_cache
import fitz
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
    private=Path(os.environ.get('STUDY_LIBRARY_DIR',str(root/'data/private')))
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS study_roles(user_id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role='admin'), created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS library_progress(user_id TEXT NOT NULL,item_id TEXT NOT NULL,status TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',minutes INTEGER NOT NULL DEFAULT 0,solved INTEGER NOT NULL DEFAULT 0,revealed INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL,PRIMARY KEY(user_id,item_id));
        ''')
    from ctf_learning import Learning
    learning=Learning(db,root,private)
    def optional(authorization: str=Header(default='')):
        return user(authorization) if authorization else None
    def all_items():
        result=[]
        for name in ['gsat','ctf','term']:
            p=private/(name+'.json')
            if p.exists():result.extend(json.loads(p.read_text()))
        from ctf_education import load
        result.extend(load(private))
        overrides=private/'ctf-learning-overrides.json'
        if overrides.exists():
            overlay=json.loads(overrides.read_text())
            for item in result:
                if item['id'] in overlay:item.update(overlay[item['id']])
        for manifest in (private/'education').glob('*-practice-*/manifest.json'):
            result.append(json.loads(manifest.read_text()))
        from ctf_readiness import check
        for item in result:
            if item.get('track')=='ctf':check(item,private)
        from ctf_series import SERIES
        for category,(title,description) in SERIES.items():
            group=[i for i in result if i.get('track')=='ctf' and i.get('subject')==category]
            group.sort(key=lambda i:(i.get('difficulty',{}).get('rank',99),i.get('series_position',999),i['id']))
            for n,item in enumerate(group,1):
                item['series']={'id':category,'title':title,'description':description,'order':list(SERIES).index(category)}
                item['series_position']=n
        return result
    def allowed(item,uid):return item.get('visibility')=='public' or uid==item.get('owner_user_id')
    def get(iid,uid):
        item=next((i for i in all_items() if i['id']==iid),None)
        if not item or not allowed(item,uid):raise HTTPException(404,'找不到資料或無存取權限')
        return item
    def asset_allowed(item,a,uid):return a.get('visibility')=='public' or uid==item.get('owner_user_id')
    def safe(item,uid):
        out={k:v for k,v in item.items() if k not in ['flag_hashes','solution','source_path','assets','owner_user_id','question_index','hints','learning_card','service_fixture_sha256']}
        out['assets']=[{'index':n,'name':a['name'],'size':a.get('size'),'pages':a.get('pages'),'visibility':a['visibility']} for n,a in enumerate(item['assets']) if asset_allowed(item,a,uid)]
        out['can_grade']=bool(item.get('flag_hashes'))
        if item['track']=='term':
            from scripts.material_inventory import paper_flags,paper_asset_name
            out['material_flags']=paper_flags(item)
            for asset in out['assets']:asset['name']=paper_asset_name(asset['name'],item.get('answer_status'))
        if item['track'] in ('term','gsat'):out['can_read_answers']=uid==item.get('owner_user_id')
        if uid:
            with db() as c:
                p=c.execute('SELECT status,note,minutes,solved,revealed,updated FROM library_progress WHERE user_id=? AND item_id=?',(uid,item['id'])).fetchone()
                out['progress']=dict(p) if p else None
        if item['track']=='ctf':
            out['learning']=learning.state(uid,item['id'])
            if out['learning']['completed'] or out['learning']['status'] in ('revealed','mastered'):
                out['learning_card']=item.get('learning_card')
        return out
    learning.install(app,user,get,safe,all_items)
    @app.get('/study/api/access')
    def access(uid=Depends(optional)):
        items=all_items()
        return {'authenticated':uid is not None,'gsat':bool(uid and any(i['track']=='gsat' and allowed(i,uid) for i in items)), 'ctf':bool(uid and any(i['track']=='ctf' and allowed(i,uid) for i in items))}
    @app.get('/study/api/me')
    def me(uid=Depends(user),authorization:str=Header(default='')):
        claims=jwt.get_unverified_claims(authorization[7:]) # user dependency already verified this token
        with db() as c:
            r=c.execute('SELECT role FROM study_roles WHERE user_id=?',(uid,)).fetchone()
            role=r['role'] if r else claims.get('role', 'guest' if uid.startswith('guest_') else 'student')
            username=claims.get('username') or claims.get('display_name') or ('訪客' if uid.startswith('guest_') else uid)
            try:
                from vocab import record_study_user
                record_study_user(c, uid, username, claims.get('display_name') or '', role)
            except Exception:
                pass
        return {'id':uid,'role':role,'username':username}
    @app.get('/study/api/library')
    def listing(track:Literal['gsat','ctf','term']='gsat',uid=Depends(user),q:str=Query(default='',max_length=200)):
        terms=q.casefold().split() if isinstance(q,str) else []
        def matches(item):
            if not terms:return True
            text=' '.join(str(item.get(k,'')) for k in ('title','year','subject','description'))
            if item['track'] in ('term','gsat'):
                # Search only prompt fields. Private answer text is never searched
                # for public readers, even indirectly via a matching paper ID.
                text+=' '+ ' '.join(str(row.get(k,'')) for row in indexed_questions(item)
                                     for k in ('stem','number','section','options'))
            text=text.casefold()
            return all(term in text for term in terms)
        return [safe(i,uid) for i in all_items() if i['track']==track and allowed(i,uid) and matches(i)]
    @app.get('/study/api/library/{iid}')
    def detail(iid:str,uid=Depends(user)):return safe(get(iid,uid),uid)
    def resolve_asset(item,index,uid):
        if index<0 or index>=len(item['assets']):raise HTTPException(404)
        asset=item['assets'][index]
        if not asset_allowed(item,asset,uid):raise HTTPException(404)
        path=(private/asset['path']).resolve()
        if not path.is_relative_to(private.resolve()) or not path.is_file():raise HTTPException(404)
        return asset,path
    @app.get('/study/api/library/{iid}/files/{index}')
    def download(iid:str,index:int,uid=Depends(user)):
        item=get(iid,uid)
        a,path=resolve_asset(item,index,uid)
        return FileResponse(path,filename=Path(a['name']).name+('.pdf' if path.suffix=='.pdf' and not a['name'].endswith('.pdf') else ''),media_type='application/pdf' if path.suffix=='.pdf' else 'application/octet-stream',headers={'Cache-Control':'no-store','Content-Security-Policy':"sandbox; default-src 'none'"})
    @lru_cache(maxsize=16)
    def page_image(path,mtime,page):
        with fitz.open(path) as doc:
            if not 1<=page<=len(doc):raise HTTPException(404,'找不到原卷頁面')
            # Bound memory and CPU for unusually large source pages.
            sheet=doc[page-1]
            scale=min(1.6,1800/max(sheet.rect.width,sheet.rect.height))
            return sheet.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes('png')
    @app.get('/study/api/library/{iid}/files/{index}/pages/{page}')
    def original_page(iid:str,index:int,page:int,uid=Depends(user)):
        item=get(iid,uid)
        a,path=resolve_asset(item,index,uid)
        if path.suffix.lower()!='.pdf':raise HTTPException(404)
        try:payload=page_image(str(path),path.stat().st_mtime_ns,page)
        except (RuntimeError,ValueError):raise HTTPException(404,'原卷無法讀取')
        return Response(payload,media_type='image/png',headers={'Cache-Control':'no-store'})
    def indexed_questions(item):
        if not item.get('question_index'):return []
        path=(private/item['question_index']).resolve()
        if not path.is_relative_to(private.resolve()) or not path.is_file():raise HTTPException(404)
        return json.loads(path.read_text())
    @app.get('/study/api/library/{iid}/questions')
    def paper_questions(iid:str,uid=Depends(user)):
        item=get(iid,uid)
        if item['track'] not in ('term','gsat'):raise HTTPException(404)
        # This endpoint never sends answer fields, even to the owner.
        fields=('id','number','section','stem','question_type','page_hint','content_status','flags','options')
        return [{k:q[k] for k in fields if k in q} for q in indexed_questions(item)]
    @app.get('/study/api/library/{iid}/questions/{qid}/answer')
    def paper_answer(iid:str,qid:str,uid=Depends(user)):
        item=get(iid,uid)
        if item['track'] not in ('term','gsat'):raise HTTPException(404)
        if uid!=item.get('owner_user_id'):raise HTTPException(404)
        q=next((q for q in indexed_questions(item) if q['id']==qid),None)
        if not q:raise HTTPException(404)
        return {'answer':q.get('answer',''),'explanation':q.get('explanation',''),
                'source_reference_required':q.get('content_status')!='verified',
                'flags':q.get('flags',[])}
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
            if item['track']=='ctf':learning.event(c,uid,iid,'correct' if correct else 'incorrect')
        return {'correct':correct}
    @app.post('/study/api/library/{iid}/solution')
    def solution(iid:str,uid=Depends(user)):
        item=get(iid,uid)
        if item['track']!='ctf':raise HTTPException(404)
        with db() as c:
            ensure(c,uid,iid);c.execute('UPDATE library_progress SET revealed=1,updated=? WHERE user_id=? AND item_id=?',(time.time(),uid,iid))
            learning.event(c,uid,iid,'solution')
        return {'solution':item.get('solution','沒有解答')}

    def source_reference(sha,uid):
        if not sha:return None
        item=next((i for i in all_items() if i['track']=='term' and i.get('source_sha256')==sha and allowed(i,uid)),None)
        return {'id':item['id'],'title':item['title']} if item else None

    return {'learning':learning,'source_reference':source_reference,'listing':listing,'get':get,'safe':safe,'asset_allowed':asset_allowed}
