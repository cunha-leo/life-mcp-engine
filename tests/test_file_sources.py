import hashlib
import json
from pathlib import Path

import pytest

from life_mcp.file_sources import FileManifestSourceProvider
from life_mcp.continuity_service import TrustedAccess

TEXT = b'# LIFE Start\nVerified canonical text'


def build_provider(tmp_path, *, relative='docs/START.md', digest=None,
                   grant=True, project='LIFE-CORE-RECOVERY'):
    root = tmp_path / 'root'
    root.mkdir()
    target = root / 'docs' / 'START.md'
    target.parent.mkdir()
    target.write_bytes(TEXT)
    manifest = tmp_path / 'sources.json'
    manifest.write_text(json.dumps({
        'schema':'life.sources.v1',
        'sources':[{
            'project_id':project, 'ref':'core/starts/START.md',
            'revision':'R13', 'kind':'start',
            'path':relative,'sha256':digest or hashlib.sha256(TEXT).hexdigest(),
            'priority':1,
        }]
    }),encoding='utf-8')
    grants = {project:frozenset({'core/starts/START.md'})} if grant else {}
    return FileManifestSourceProvider(root,manifest,trusted_grants=grants),target


def test_source_is_pinned_and_authorized(tmp_path):
    provider, _ = build_provider(tmp_path)
    access = TrustedAccess('human',frozenset({'LIFE-CORE-RECOVERY'}),'codex')
    sources = provider.list_sources('LIFE-CORE-RECOVERY',access)
    assert len(sources)==1 and sources[0].revision=='R13'
    assert provider.read_source('core/starts/START.md','R13',access)==TEXT


def test_no_grant_denies_source(tmp_path):
    provider,_ = build_provider(tmp_path, grant=False)
    access=TrustedAccess('human',frozenset({'LIFE-CORE-RECOVERY'}),'gemini')
    assert provider.list_sources('LIFE-CORE-RECOVERY',access)==()
    with pytest.raises(PermissionError):
        provider.read_source('core/starts/START.md','R13',access)


def test_wrong_project_denied(tmp_path):
    provider,_=build_provider(tmp_path)
    access=TrustedAccess('human',frozenset({'OTHER'}),'openai-chat')
    assert provider.list_sources('LIFE-CORE-RECOVERY',access)==()


def test_digest_changed_after_manifest_denied(tmp_path):
    provider,target=build_provider(tmp_path)
    access=TrustedAccess('human',frozenset({'LIFE-CORE-RECOVERY'}),'claude')
    target.write_bytes(b'tampered')
    with pytest.raises(ValueError):
        provider.read_source('core/starts/START.md','R13',access)


def test_traversal_rejected(tmp_path):
    with pytest.raises(ValueError):
        build_provider(tmp_path,relative='../outside.md')


def test_absolute_path_rejected(tmp_path):
    with pytest.raises(ValueError):
        build_provider(tmp_path,relative=str((tmp_path/'outside.md').resolve()))


def test_manifest_malformed_digest_rejected(tmp_path):
    with pytest.raises(ValueError):
        build_provider(tmp_path,digest='not-a-hash')


def test_wrong_revision_denied(tmp_path):
    provider,_=build_provider(tmp_path)
    access=TrustedAccess('human',frozenset({'LIFE-CORE-RECOVERY'}),'codex')
    with pytest.raises(PermissionError):
        provider.read_source('core/starts/START.md','R12',access)
