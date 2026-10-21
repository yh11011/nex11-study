from pathlib import Path

import pytest

from scripts import file_publication as publication


def test_preflight_leaves_every_target_unchanged(tmp_path):
    a=tmp_path/'catalog.json';a.write_bytes(b'original')
    with pytest.raises(ValueError):
        publication.publish_files({a:b'new',tmp_path/'absent/index.json':b'index'},tmp_path/'journal.json')
    assert a.read_bytes()==b'original' and not (tmp_path/'journal.json').exists()


def test_failure_rolls_back_existing_and_new_files(tmp_path,monkeypatch):
    a,b=tmp_path/'catalog.json',tmp_path/'term.json';a.write_bytes(b'old-a');b.write_bytes(b'old-b')
    created=tmp_path/'new-index.json';write=publication._write
    def fail(path,data,mode=0o600):
        if path==b and data==b'new-b':raise OSError('synthetic disk failure')
        return write(path,data,mode)
    monkeypatch.setattr(publication,'_write',fail)
    with pytest.raises(OSError):publication.publish_files({a:b'new-a',created:b'new-index',b:b'new-b'},tmp_path/'journal.json')
    assert a.read_bytes()==b'old-a' and b.read_bytes()==b'old-b' and not created.exists()
    assert not (tmp_path/'journal.json').exists()


def test_interrupted_publication_recovers_before_next_update(tmp_path,monkeypatch):
    a,b=tmp_path/'catalog.json',tmp_path/'term.json';a.write_bytes(b'old-a');b.write_bytes(b'old-b')
    journal=tmp_path/'journal.json';write=publication._write
    def interrupt(path,data,mode=0o600):
        if path==b and data==b'new-b':raise KeyboardInterrupt()
        return write(path,data,mode)
    monkeypatch.setattr(publication,'_write',interrupt)
    with pytest.raises(KeyboardInterrupt):publication.publish_files({a:b'new-a',b:b'new-b'},journal)
    assert a.read_bytes()==b'new-a' and journal.is_file()
    assert publication.recover_publication(journal)
    assert a.read_bytes()==b'old-a' and b.read_bytes()==b'old-b'
    publication.publish_files({a:b'final-a',b:b'final-b'},journal)
    assert a.read_bytes()==b'final-a' and b.read_bytes()==b'final-b' and not journal.exists()


def test_success_preserves_existing_permissions(tmp_path):
    target=tmp_path/'catalog.json';target.write_bytes(b'old');target.chmod(0o640)
    publication.publish_files({target:b'new'},tmp_path/'journal.json')
    assert target.read_bytes()==b'new' and target.stat().st_mode&0o777==0o640
