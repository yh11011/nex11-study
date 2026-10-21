"""Recoverable publication of a prepared set of catalog and index files.

All bytes and parent directories are validated before the first target changes.
Exceptions restore the old set; an interrupted process leaves a journal that is
rolled back before the next publication or production application startup.
"""
import fcntl
import hashlib
import json
import os
import shutil
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path


def _write(path, data, mode=0o600):
    fd,name=tempfile.mkstemp(prefix='.study-publish-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.chmod(name,mode);os.replace(name,path)
        parent=os.open(path.parent,os.O_RDONLY)
        try:os.fsync(parent)
        finally:os.close(parent)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def _locked(journal):
    journal.parent.mkdir(parents=True,exist_ok=True)
    with journal.with_suffix(journal.suffix+'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield


def _recover(journal):
    if not journal.exists():return False
    record=json.loads(journal.read_text());backup=Path(record['backup_dir'])
    if backup.parent.resolve()!=journal.parent.resolve() or not backup.name.startswith('study-publication-'):
        raise ValueError('Unsafe publication backup path')
    for entry in record['entries']:
        if entry['existed']:
            saved=backup/entry['backup']
            if hashlib.sha256(saved.read_bytes()).hexdigest()!=entry['sha256']:
                raise ValueError('Publication recovery backup checksum mismatch')
    for entry in record['entries']:
        target=Path(entry['target'])
        if entry['existed']:_write(target,(backup/entry['backup']).read_bytes(),entry['mode'])
        else:target.unlink(missing_ok=True)
    journal.unlink();shutil.rmtree(backup)
    return True


def recover_publication(journal):
    journal=Path(journal)
    if not journal.exists():return False
    with _locked(journal):return _recover(journal)


def publish_files(updates,journal,finalize=None,validate=None):
    """Publish prepared files, retaining recovery data through final validation.

    finalize runs under the publication lock after all files have been written.
    A failure restores metadata; a process interruption leaves recovery evidence.
    Callers that also commit a database must reconcile it from the restored
    catalog before restarting readers (the API does this at startup).
    """
    journal=Path(journal)
    updates={Path(path).absolute():data for path,data in updates.items()}
    for path,data in updates.items():
        if not path.parent.is_dir() or path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('Invalid publication target: '+str(path))
        if not isinstance(data,bytes):raise TypeError('Publication bytes must be prepared in advance')
    with _locked(journal):
        _recover(journal)
        if validate is not None:validate()
        backup=Path(tempfile.mkdtemp(prefix='study-publication-',dir=journal.parent))
        entries=[]
        try:
            for i,path in enumerate(updates):
                existed=path.exists();mode=stat.S_IMODE(path.stat().st_mode) if existed else 0o600
                entry={'target':str(path),'existed':existed,'mode':mode,'backup':str(i)}
                if existed:
                    data=path.read_bytes();_write(backup/str(i),data)
                    entry['sha256']=hashlib.sha256(data).hexdigest()
                entries.append(entry)
            _write(journal,json.dumps({'backup_dir':str(backup),'entries':entries}).encode())
            for entry in entries:_write(Path(entry['target']),updates[Path(entry['target'])],entry['mode'])
            if finalize is not None:finalize()
        except Exception:
            if journal.exists():_recover(journal)
            else:shutil.rmtree(backup)
            raise
        # BaseException intentionally leaves the durable journal for recovery.
        journal.unlink();shutil.rmtree(backup)
