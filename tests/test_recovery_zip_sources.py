from hashlib import sha256
from zipfile import ZipFile
import pytest

from life_mcp.continuity_service import TrustedAccess
from life_mcp.recovery_zip_sources import RecoveryMember, RecoveryZipSourceProvider

MEMBERS=(RecoveryMember('LIFE','continuity/START-HERE-LIFE-RECOVERY.md',
                        'continuity/START-HERE-LIFE-RECOVERY.md','R13','start',1),)


def make_source(tmp_path, *, archive_sha=None, grants=True):
    archive=tmp_path/'R13.zip'
    with ZipFile(archive,'w') as z:
        z.writestr('continuity/START-HERE-LIFE-RECOVERY.md','# Project start')
    digest=sha256(archive.read_bytes()).hexdigest()
    source=RecoveryZipSourceProvider(
        archive,expected_sha256=archive_sha or digest,members=MEMBERS,
        trusted_grants={'LIFE':frozenset({MEMBERS[0].ref})} if grants else {})
    return source,archive


def test_zip_source_verified_by_full_digest(tmp_path):
    source,_=make_source(tmp_path)
    access=TrustedAccess('actor',frozenset({'LIFE'}),'codex')
    result=source.list_sources('LIFE',access)
    assert len(result)==1 and result[0].digest==sha256(b'# Project start').hexdigest()
    assert source.read_source(MEMBERS[0].ref,'R13',access)==b'# Project start'


def test_archive_digest_mismatch_fails(tmp_path):
    with pytest.raises(ValueError,match='digest mismatch'):
        make_source(tmp_path,archive_sha='a'*64)


def test_ungranted_source_denied(tmp_path):
    source,_=make_source(tmp_path,grants=False)
    access=TrustedAccess('actor',frozenset({'LIFE'}),'claude')
    assert source.list_sources('LIFE',access)==()
    with pytest.raises(PermissionError):
        source.read_source(MEMBERS[0].ref,'R13',access)


def test_altered_archive_after_open_denied(tmp_path):
    source,archive=make_source(tmp_path)
    with ZipFile(archive,'a') as z:
        z.writestr('added','changed')
    access=TrustedAccess('actor',frozenset({'LIFE'}),'gemini')
    with pytest.raises(ValueError,match='changed'):
        source.read_source(MEMBERS[0].ref,'R13',access)


def test_wrong_revision_denied(tmp_path):
    source,_=make_source(tmp_path)
    access=TrustedAccess('actor',frozenset({'LIFE'}),'chatgpt')
    with pytest.raises(PermissionError):
        source.read_source(MEMBERS[0].ref,'R12',access)
