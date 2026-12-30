"""Single durable worker. Untrusted Python runs only under pinned gVisor containers."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import sys
import sqlite3
import subprocess
import tempfile
import time
import uuid

from apcs import encoded, init_schema

ROOT = Path(__file__).resolve().parent
LAUNCH = '''import os,resource
resource.setrlimit(resource.RLIMIT_CPU, (int(os.environ['CPU_SECONDS']),int(os.environ['CPU_SECONDS'])+1))
resource.setrlimit(resource.RLIMIT_AS, (512*1024*1024,512*1024*1024))
resource.setrlimit(resource.RLIMIT_FSIZE, (1048576,1048576))
resource.setrlimit(resource.RLIMIT_NOFILE, (64,64))
os.execv('/usr/local/bin/python3',['python3','-I','-B','/submission/main.py'])
'''


class Runner:
    def __init__(self, image, workspace, namespace='production'):
        if not image.startswith('sha256:') or len(image) != 71:
            raise ValueError('A pinned local Docker image ID is required')
        self.image, self.workspace, self.namespace = image, Path(workspace), namespace
        self.workspace.mkdir(parents=True, exist_ok=True)
        info = json.loads(subprocess.check_output(['docker', 'info', '--format', '{{json .Runtimes}}'], timeout=15))
        if 'runsc' not in info:
            raise RuntimeError('gVisor runsc is required; refusing fallback')
        subprocess.run(['docker', 'image', 'inspect', image], stdout=subprocess.DEVNULL, check=True, timeout=15)

    def cleanup(self):
        ids = subprocess.check_output(['docker', 'ps', '-aq', '--filter', f'label=study.apcs={self.namespace}'], timeout=15).decode().split()
        if ids:
            subprocess.run(['docker', 'rm', '-f', *ids], stdout=subprocess.DEVNULL, check=True, timeout=20)

    def run(self, code, stdin, limits=None, budget=120):
        limits = limits or {}
        cpu = min(10, max(1, int(limits.get('cpu_seconds', 2))))
        wall = min(20, max(1, float(limits.get('wall_seconds', 5))), budget)
        name = 'study-apcs-' + uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix='submission-', dir=self.workspace) as tmp:
            path = Path(tmp)
            path.chmod(0o755)
            (path / 'main.py').write_text(code)
            (path / 'main.py').chmod(0o444)
            args = ['docker', 'run', '-i', '--name', name, '--label', f'study.apcs={self.namespace}',
                    '--runtime=runsc', '--network=none', '--ipc=none', '--read-only', '--cap-drop=ALL',
                    '--security-opt=no-new-privileges', '--user=65534:65534', '--memory=256m',
                    '--memory-swap=256m', '--cpus=1', '--pids-limit=32',
                    '--ulimit', 'nofile=64:64', '--ulimit', 'nproc=32:32',
                    '--ulimit', 'fsize=1048576:1048576', '--ulimit', 'core=0:0',
                    '--tmpfs', '/tmp:rw,noexec,nosuid,nodev,size=32m', '--workdir=/tmp',
                    '--mount', f'type=bind,src={path},dst=/submission,readonly',
                    '--env', f'CPU_SECONDS={cpu}', '--env', 'PYTHONDONTWRITEBYTECODE=1',
                    '--log-driver=none', self.image, 'python3', '-I', '-c', LAUNCH]
            start = time.monotonic()
            out, err, verdict = bytearray(), bytearray(), None
            # Input file avoids blocking the controller on a submission that never reads stdin.
            with tempfile.TemporaryFile() as input_file:
                input_file.write(stdin.encode()); input_file.seek(0)
                proc = subprocess.Popen(args, stdin=input_file, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                try:
                    with selectors.DefaultSelector() as selector:
                        for stream, buffer in ((proc.stdout, out), (proc.stderr, err)):
                            os.set_blocking(stream.fileno(), False)
                            selector.register(stream, selectors.EVENT_READ, buffer)
                        while selector.get_map():
                            if time.monotonic() - start > wall + 2:  # bounded container startup allowance
                                verdict = 'TLE'; break
                            for key, _ in selector.select(0.05):
                                chunk = os.read(key.fileobj.fileno(), 65536)
                                if not chunk:
                                    selector.unregister(key.fileobj)
                                else:
                                    key.data.extend(chunk)
                                    if len(out) + len(err) > 1048576:
                                        verdict = 'OLE'; break
                            if verdict: break
                    if verdict:
                        proc.kill()
                        proc.stdout.close(); proc.stderr.close()
                        subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                        proc.wait(timeout=10)
                    else:
                        proc.wait(timeout=10)
                        state = json.loads(subprocess.check_output(['docker', 'inspect', '--format', '{{json .State}}', name], timeout=10))
                        if state.get('Error') or proc.returncode in (125, 126, 127): verdict = 'IE'
                        elif state.get('OOMKilled') or (state['ExitCode'] != 0 and b'MemoryError' in err): verdict = 'MLE'
                        elif state['ExitCode'] in (137, 152): verdict = 'TLE'
                        elif state['ExitCode'] != 0: verdict = 'RE'
                        else: verdict = 'OK'
                except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                    print('APCS runtime controller:', type(exc).__name__, str(exc)[:500], file=sys.stderr, flush=True)
                    verdict = 'IE'
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        with contextlib.suppress(subprocess.SubprocessError):
                            proc.wait(timeout=5)
                    proc.stdout.close(); proc.stderr.close()
                    subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
            if verdict in ('IE', 'RE'):
                print('APCS execution diagnostic:', proc.returncode, bytes(err[:2048]).decode('utf-8','replace'), file=sys.stderr, flush=True)
            return {'verdict': verdict, 'stdout': bytes(out[:1048576]).decode('utf-8', 'replace'),
                    'stderr': bytes(err[:8192]).decode('utf-8', 'replace'), 'seconds': round(time.monotonic() - start, 3)}


def matches(actual, expected, comparator='tokens'):
    if comparator == 'lines':
        return actual.replace('\r\n', '\n').rstrip('\n') == expected.replace('\r\n', '\n').rstrip('\n')
    return actual.split() == expected.split()


def evaluate(runner, p, code, mode):
    cases = p['samples'] if mode == 'sample' else p['samples'] + p['tests']
    results = []; passed = 0; started = time.monotonic()
    for case in cases:
        remaining = 120 - (time.monotonic() - started)
        if remaining <= 0:
            return {'verdict': 'TLE', 'passed': passed, 'total': len(cases), 'scope': mode}
        result = runner.run(code, case['input'], p.get('limits'), budget=remaining)
        verdict = result['verdict']
        if verdict == 'OK':
            verdict = 'AC' if matches(result['stdout'], case['output'], p.get('comparator', 'tokens')) else 'WA'
        if verdict == 'AC': passed += 1
        if mode == 'sample':
            results.append({**result, 'verdict': verdict, 'expected': case['output']})
        if verdict != 'AC':
            return {'verdict': verdict, 'passed': passed, 'total': len(cases), 'scope': mode, 'samples': results}
    return {'verdict': 'AC', 'passed': passed, 'total': len(cases), 'scope': mode, 'samples': results}


@contextlib.contextmanager
def connection(path):
    c = sqlite3.connect(path, timeout=15); c.row_factory = sqlite3.Row
    try:
        yield c; c.commit()
    except BaseException:
        c.rollback(); raise
    finally: c.close()


def process_one(db_path, runner):
    with connection(db_path) as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute("INSERT OR REPLACE INTO apcs_meta VALUES('worker',?)", (encoded({'time': time.time(), 'runtime': runner.image}),))
        row = c.execute("SELECT * FROM apcs_submissions WHERE state='queued' ORDER BY created,id LIMIT 1").fetchone()
        if not row: return False
        c.execute("UPDATE apcs_submissions SET state='running',started=?,runtime=? WHERE id=?", (time.time(), runner.image, row['id']))
        p = json.loads(c.execute('SELECT content FROM apcs_versions WHERE id=?', (row['version_id'],)).fetchone()[0])
    try:
        result = evaluate(runner, p, row['code'], row['mode'])
    except Exception:
        result = {'verdict': 'IE', 'scope': row['mode']}
    with connection(db_path) as c:
        c.execute("UPDATE apcs_submissions SET state='done',result=?,finished=? WHERE id=?", (encoded(result), time.time(), row['id']))
    print(encoded({'submission': row['id'], 'verdict': result['verdict']}), flush=True)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, default=ROOT/'data/study.db')
    parser.add_argument('--image-file', type=Path, default=ROOT/'data/private/apcs/runtime-image.txt')
    args = parser.parse_args()
    args.db = args.db.resolve()
    lock_path = args.db.with_suffix('.apcs-worker.lock')
    with lock_path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        namespace = hashlib.sha256(str(args.db).encode()).hexdigest()[:16]
        runner = Runner(args.image_file.read_text().strip(), args.db.parent/'apcs-jobs', namespace)
        runner.cleanup()
        with connection(args.db) as c:
            init_schema(c)
            c.execute("UPDATE apcs_submissions SET state='queued',started=NULL WHERE state='running'")
        stopping = False
        def stop(*_):
            nonlocal stopping
            stopping = True
        signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
        try:
            while not stopping:
                if not process_one(args.db, runner): time.sleep(1)
        finally:
            runner.cleanup()
            with connection(args.db) as c:
                c.execute("DELETE FROM apcs_meta WHERE key='worker'")


if __name__ == '__main__':
    main()
