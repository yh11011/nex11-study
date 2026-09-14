"""SQLite online backup, without copying a live WAL database as a plain file."""
import os
import sqlite3
from datetime import datetime,timezone
from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=Path(os.environ.get('STUDY_DB',root/'data/study.db'))
if not source.is_file():raise SystemExit('No Study database exists yet.')
out=root/'data/backups';out.mkdir(mode=0o700,exist_ok=True)
target=out/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.db')
with sqlite3.connect(source) as src, sqlite3.connect(target) as dest:src.backup(dest)
target.chmod(0o600)
print(target)
