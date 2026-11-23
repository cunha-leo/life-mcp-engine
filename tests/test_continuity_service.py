from hashlib import sha256
import pytest

from life_mcp.contracts import ProjectProfile, ProjectState, ProjectStatus
from life_mcp.continuity_runtime import Request, Source
from life_mcp.continuity_service import TrustedAccess, build_context_bundle

DATA = b'# Handoff\nProjeto em andamento. Decisao validada.'
DIGEST = sha256(DATA).hexdigest()


class FakeRepo:
    def __init__(self, data=DATA):
        self.data = data

    def resolve_project(self, project_id, access):
        return (
            ProjectProfile('life', 'LIFE', 'scope@1', 'v1', allowed_source_refs=('handoff.md',)),
            ProjectState('life', ProjectStatus.INTERRUPTED, latest_checkpoint_ref='handoff.md'),
        )

    def list_sources(self, project_id, access):
        return (Source('handoff.md', 'r13', 'handoff', 'life', True, 1, DIGEST),)

    def read_source(self, ref, revision, access):
        assert ref == 'handoff.md' and revision == 'r13'
        return self.data


def bundle(adapter='openai-chat', data=DATA):
    request = Request('request1', 'actor1', adapter, 'chat', 'life')
    access = TrustedAccess('actor1', frozenset({'life'}), adapter)
    return build_context_bundle(request, access, FakeRepo(data))


def test_end_to_end_verified_context():
    result = bundle()
    assert result.evidence_status == 'VERIFIED_READ'
    assert result.action == 'RESUME'
    assert result.selected[0].digest == DIGEST
    assert 'Decisao validada' in result.selected[0].text


def test_portable_same_context_across_providers():
    chat = bundle('openai-chat')
    claude = bundle('anthropic-cli')
    assert chat.selected == claude.selected
    assert chat.plan['source_fingerprint'] == claude.plan['source_fingerprint']
    assert chat.adapter_id != claude.adapter_id


def test_tampered_source_rejected():
    result = bundle(data=b'altered')
    assert result.evidence_status == 'UNAVAILABLE'
    assert result.selected == ()
    assert result.errors == ('SOURCE_REVISION_OR_DIGEST_MISMATCH:handoff.md',)


def test_fake_caller_denied():
    request = Request('request1', 'actor1', 'openai-chat', 'chat', 'life')
    with pytest.raises(PermissionError):
        build_context_bundle(request, TrustedAccess('actor2', frozenset({'life'}), 'openai-chat'), FakeRepo())


def test_denied_project_cannot_leak_sources():
    request = Request('request1', 'actor1', 'openai-chat', 'chat', 'life')
    with pytest.raises(PermissionError):
        build_context_bundle(request, TrustedAccess('actor1', frozenset(), 'openai-chat'), FakeRepo())
