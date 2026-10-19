"""Additive learning records; legacy notes and attempts remain untouched."""
import json,time
from fastapi import Depends,HTTPException
from ctf_path import ROWS,STAGES
from ctf_education import IDS,generate
from ctf_runtime import RuntimeManager

class Learning:
    def __init__(self,db,root,private):
        self.db,self.private=db,private
        self.runtime=RuntimeManager(root,private)
        with db() as c:c.executescript('''
CREATE TABLE IF NOT EXISTS ctf_learning_state(
 user_id TEXT NOT NULL,item_id TEXT NOT NULL,started INTEGER NOT NULL DEFAULT 0,
 hint_level INTEGER NOT NULL DEFAULT 0 CHECK(hint_level BETWEEN 0 AND 3),
 mastered INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL,
 PRIMARY KEY(user_id,item_id));
CREATE TABLE IF NOT EXISTS ctf_learning_events(
 id INTEGER PRIMARY KEY,user_id TEXT NOT NULL,item_id TEXT NOT NULL,
 event TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '{}',created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ctf_events_owner ON ctf_learning_events(user_id,item_id,id);
CREATE TABLE IF NOT EXISTS ctf_reinforcements(
 user_id TEXT NOT NULL,original_id TEXT NOT NULL,practice_id TEXT NOT NULL,
 created REAL NOT NULL,completed REAL,
 PRIMARY KEY(user_id,original_id));
''')
    def event(self,c,uid,iid,event,detail=None):
        now=time.time()
        c.execute('INSERT OR IGNORE INTO ctf_learning_state(user_id,item_id,updated) VALUES(?,?,?)',(uid,iid,now))
        c.execute('INSERT INTO ctf_learning_events(user_id,item_id,event,detail,created) VALUES(?,?,?,?,?)',(uid,iid,event,json.dumps(detail or {}),now))
        c.execute('UPDATE ctf_learning_state SET updated=? WHERE user_id=? AND item_id=?',(now,uid,iid))
        if event=='start':c.execute('UPDATE ctf_learning_state SET started=1 WHERE user_id=? AND item_id=?',(uid,iid))
        if event=='hint':c.execute('UPDATE ctf_learning_state SET hint_level=max(hint_level,?) WHERE user_id=? AND item_id=?',(detail['level'],uid,iid))
        if event=='correct':
            p=c.execute('SELECT revealed FROM library_progress WHERE user_id=? AND item_id=?',(uid,iid)).fetchone()
            s=c.execute('SELECT hint_level FROM ctf_learning_state WHERE user_id=? AND item_id=?',(uid,iid)).fetchone()
            if not (p and p['revealed']) and not s['hint_level']:
                assignments=c.execute('SELECT original_id FROM ctf_reinforcements WHERE user_id=? AND practice_id=? AND completed IS NULL',(uid,iid)).fetchall()
                for a in assignments:
                    c.execute('UPDATE ctf_learning_state SET mastered=1,updated=? WHERE user_id=? AND item_id=?',(now,uid,a['original_id']))
                    c.execute('UPDATE ctf_reinforcements SET completed=? WHERE user_id=? AND original_id=?',(now,uid,a['original_id']))
                    self.event(c,uid,a['original_id'],'mastered',{'practice_id':iid})
    def state(self,uid,iid):
        with self.db() as c:
            s=c.execute('SELECT * FROM ctf_learning_state WHERE user_id=? AND item_id=?',(uid,iid)).fetchone()
            p=c.execute('SELECT * FROM library_progress WHERE user_id=? AND item_id=?',(uid,iid)).fetchone()
        hint=s['hint_level'] if s else 0
        status=('mastered' if s and s['mastered'] else 'revealed' if p and p['revealed'] else
                'assisted' if hint else 'solved' if p and p['solved'] else
                'in_progress' if (s and s['started']) or hint or (p and p['status']=='working') else 'unsolved')
        return {'status':status,'hint_level':hint,'help_used':'solution viewed' if p and p['revealed'] else 'hint '+str(hint) if hint else 'no hint',
                'completed':bool(p and p['solved']),'mastered':bool(s and s['mastered'])}
    def install(self,app,user,get,safe,all_items):
        @app.get('/study/api/ctf/path')
        def path(uid=Depends(user)):
            nodes=[]
            for position,(stage,iid,concept) in enumerate(ROWS,1):
                try:item=get(iid,uid)
                except HTTPException:continue
                nodes.append({'position':position,'stage':stage,'item':safe(item,uid),
                              'next_id':ROWS[position][1] if position<len(ROWS) else None})
            return {'id':'ctf-learning-path-v1','stages':[{'id':n,'title':title} for n,title in enumerate(STAGES,1)],'nodes':nodes}
        @app.post('/study/api/ctf/{iid}/start')
        def start(iid:str,uid=Depends(user)):
            item=get(iid,uid)
            if item['track']!='ctf' or item.get('readiness')!='ready':raise HTTPException(409,'題目未就緒')
            result=self.runtime.start(uid,item)
            with self.db() as c:self.event(c,uid,iid,'start')
            return {**result,'learning':self.state(uid,iid)}
        @app.get('/study/api/ctf/{iid}/runtime')
        def runtime(iid:str,uid=Depends(user)):return self.runtime.status(uid,get(iid,uid))
        @app.post('/study/api/ctf/{iid}/reset')
        def reset(iid:str,uid=Depends(user)):
            item=get(iid,uid)
            result=self.runtime.start(uid,item,reset=True)
            with self.db() as c:self.event(c,uid,iid,'reset')
            return result
        @app.post('/study/api/ctf/{iid}/stop')
        def stop(iid:str,uid=Depends(user)):
            get(iid,uid)
            return self.runtime.stop(uid,iid)
        @app.post('/study/api/ctf/{iid}/hints/{level}')
        def hint(iid:str,level:int,uid=Depends(user)):
            item=get(iid,uid)
            if not 1<=level<=3 or len(item.get('hints',[]))!=3:raise HTTPException(404)
            with self.db() as c:self.event(c,uid,iid,'hint',{'level':level})
            return {'hint':item['hints'][level-1],'learning':self.state(uid,iid)}
        @app.get('/study/api/ctf/{iid}/hints')
        def revealed_hints(iid:str,uid=Depends(user)):
            item=get(iid,uid)
            level=self.state(uid,iid)['hint_level']
            return {'hints':{str(n):item['hints'][n-1] for n in range(1,level+1)}}
        @app.get('/study/api/ctf/{iid}/records')
        def records(iid:str,uid=Depends(user)):
            get(iid,uid)
            with self.db() as c:events=c.execute('SELECT id,event,detail,created FROM ctf_learning_events WHERE user_id=? AND item_id=? ORDER BY id',(uid,iid)).fetchall()
            return {'learning':self.state(uid,iid),'events':[dict(e) for e in events]}
        @app.post('/study/api/ctf/{iid}/reinforcement')
        def reinforcement(iid:str,uid=Depends(user)):
            item=get(iid,uid)
            if self.state(uid,iid)['status'] not in ('revealed','mastered'):raise HTTPException(409,'先完成練習或查看解法後再選補強題')
            with self.db() as c:r=c.execute('SELECT practice_id FROM ctf_reinforcements WHERE user_id=? AND original_id=?',(uid,iid)).fetchone()
            replace=False
            if r:
                practice_state=self.state(uid,r['practice_id'])
                replace=practice_state['hint_level']>0 or practice_state['status']=='revealed'
                if not replace:return safe(get(r['practice_id'],uid),uid)
            if iid in IDS:
                import secrets
                practice=generate(self.private,iid,secrets.token_hex(8))
            else:
                # Select only genuinely comparable existing problems: same objective and rank.
                candidates=[i for i in all_items() if i['id']!=iid and i.get('concept')==item.get('concept') and item.get('difficulty',{}).get('rank',99)!=99 and i.get('difficulty',{}).get('rank')==item.get('difficulty',{}).get('rank') and i.get('readiness')=='ready']
                practice=next((i for i in candidates if self.state(uid,i['id'])['status']=='unsolved'),None)
                if practice is None:raise HTTPException(409,'目前沒有相同概念與難度的未作答補強題；不以簡化題冒充原題難度。')
            with self.db() as c:
                # A concurrent request may already have assigned a candidate; preserve first assignment.
                c.execute('INSERT OR IGNORE INTO ctf_reinforcements(user_id,original_id,practice_id,created) VALUES(?,?,?,?)',(uid,iid,practice['id'],time.time()))
                if replace:c.execute('UPDATE ctf_reinforcements SET practice_id=?,created=?,completed=NULL WHERE user_id=? AND original_id=? AND practice_id=?',(practice['id'],time.time(),uid,iid,r['practice_id']))
                assigned=c.execute('SELECT practice_id FROM ctf_reinforcements WHERE user_id=? AND original_id=?',(uid,iid)).fetchone()['practice_id']
                self.event(c,uid,iid,'reinforcement',{'practice_id':assigned})
            return safe(get(assigned,uid),uid)
