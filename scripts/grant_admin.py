"""Grant a Study-local role to an existing auth account. Does not alter JWT/auth."""
import argparse,sqlite3,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('username');a=p.parse_args()
r=Path(__file__).resolve().parents[1]
with sqlite3.connect('file:'+str(r.parent/'auth/auth.db')+'?mode=ro',uri=True) as c:
 rows=c.execute('SELECT id,username FROM users WHERE lower(username)=lower(?)',(a.username,)).fetchall()
if len(rows)!=1:raise SystemExit('Account must match exactly one existing user')
with sqlite3.connect(r/'data/study.db') as c:
 c.execute("CREATE TABLE IF NOT EXISTS study_roles(user_id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role='admin'), created REAL NOT NULL)")
 c.execute("INSERT INTO study_roles VALUES(?,'admin',?) ON CONFLICT(user_id) DO UPDATE SET role='admin'",(str(rows[0][0]),time.time()))
print('Study admin:',rows[0][1],'user_id:',rows[0][0])
