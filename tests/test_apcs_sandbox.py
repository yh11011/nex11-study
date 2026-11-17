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
