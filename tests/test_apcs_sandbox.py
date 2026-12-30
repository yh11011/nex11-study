"""Explicit opt-in integration checks against isolated gVisor, never host execution."""
import os
from pathlib import Path
import subprocess
import pytest
from apcs_worker import Runner

pytestmark=pytest.mark.skipif(os.environ.get('STUDY_TEST_APCS_SANDBOX')!='1',reason='requires explicitly enabled local gVisor integration')

@pytest.fixture(scope='module')
def runner(tmp_path_factory):
    image=Path('data/private/apcs/runtime-image.txt').read_text().strip()
    r=Runner(image,tmp_path_factory.mktemp('apcs-sandbox'),'integration-test')
    yield r
    r.cleanup()

@pytest.mark.parametrize('code,verdict',[
    ('print(2+3)','OK'),
    ('raise ValueError("test")','RE'),
    ('while True: pass','TLE'),
    ('x=bytearray(1024*1024*1024)','MLE'),
    ('while True: print("x"*65536)','OLE'),
])
def test_limits(runner,code,verdict):
    assert runner.run(code,'')['verdict']==verdict


def test_network_files_and_environment_are_isolated(runner):
    code='''import os,socket
assert not os.path.exists('/home/ubuntu/nex11/study/data/study.db')
assert not os.path.exists('/var/run/docker.sock')
assert 'JWT_SECRET_KEY' not in os.environ
assert sorted(os.listdir('/submission')) == ['main.py']
try:
    socket.create_connection(('1.1.1.1',443),timeout=.2)
except OSError:
    print('network blocked')
else:
    raise AssertionError('network unexpectedly available')
try:
    open('/submission/main.py','w')
except OSError:
    print('read only')
else:
    raise AssertionError('source was writable')
'''
    result=runner.run(code,'');assert result['verdict']=='OK',result
    assert result['stdout'].splitlines()==['network blocked','read only']


def test_children_and_container_cleanup(runner):
    result=runner.run('import subprocess\nfor i in range(100): subprocess.Popen(["sleep","60"])','')
    assert result['verdict'] in ('RE','TLE')
    containers=subprocess.check_output(['docker','ps','-aq','--filter','label=study.apcs=integration-test']).decode().strip()
    assert not containers


def test_tmp_disk_fill_and_dev_shm_and_recursion_and_host_probes(runner):
    # /tmp 32m limit + fsize 1MB limit
    r_fsize = runner.run('with open("/tmp/big","wb") as f:\n  for _ in range(10): f.write(b"a"*1048576)\n', '')
    assert r_fsize['verdict'] in ('RE', 'TLE', 'MLE')
    # /dev/shm IPC blocked (--ipc=none)
    r_shm = runner.run('import os\ntry:\n  open("/dev/shm/x","w").write("1")\nexcept OSError:\n  print("shm blocked")\nelse:\n  print("shm writable")', '')
    assert r_shm['verdict'] == 'OK' and 'shm blocked' in r_shm['stdout'], r_shm
    # Host sensitive files blocked
    r_host = runner.run('import os\nfor p in ("/etc/shadow","/var/run/docker.sock","/home/ubuntu/nex11/study/data/study.db"):\n  try:\n    open(p,"rb").read(1)\n  except OSError:\n    print("blocked")\n  else:\n    raise AssertionError(p)\n', '')
    assert r_host['verdict'] == 'OK' and r_host['stdout'].splitlines() == ['blocked', 'blocked', 'blocked'], r_host
    # Deep recursion / stack overflow contained safely
    r_rec = runner.run('import sys\nsys.setrecursionlimit(10**7)\ndef f(n): return f(n+1)\nf(0)\n', '')
    assert r_rec['verdict'] in ('RE', 'TLE', 'MLE'), r_rec
    # Loopback / DNS blocked
    r_net = runner.run('import socket\nfor target in (("127.0.0.1",8160),("8.8.8.8",53)):\n  try:\n    socket.create_connection(target,timeout=0.3)\n  except OSError:\n    print("blocked")\n  else:\n    raise AssertionError(target)\n', '')
    assert r_net['verdict'] == 'OK' and r_net['stdout'].splitlines() == ['blocked', 'blocked'], r_net
    containers = subprocess.check_output(['docker','ps','-aq','--filter','label=study.apcs=integration-test']).decode().strip()
    assert not containers


def test_fork_bomb_and_apcs_nul_byte_rejection(runner):
    from pydantic import ValidationError
    from apcs import Submission, Draft
    with pytest.raises(ValidationError):
        Submission(request_id='req-12345678', version='v1', mode='sample', code='print(1)\x00evil')
    with pytest.raises(ValidationError):
        Draft(code='a=1\x00b', revision=0)
    r_fork = runner.run('import os\nwhile True:\n  try:\n    os.fork()\n  except OSError:\n    break\n', '')
    assert r_fork['verdict'] in ('OK', 'RE', 'TLE', 'MLE'), r_fork
    containers = subprocess.check_output(['docker','ps','-aq','--filter','label=study.apcs=integration-test']).decode().strip()
    assert not containers
