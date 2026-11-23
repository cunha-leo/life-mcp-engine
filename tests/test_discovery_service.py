from hashlib import sha256

from life_mcp.contracts import ProjectProfile,ProjectState,ProjectStatus
from life_mcp.continuity_runtime import Request,Source
from life_mcp.continuity_service import TrustedAccess
from life_mcp.discovery_service import discover_context

START=b'# START-HERE\nProject instructions verified.'
HANDOFF=b'# handoff private'
CONTRACT=b'# Contracts\nUNKNOWN is not NEW'


class SourceRepo:
    def __init__(self,status=ProjectStatus.UNKNOWN):
        self.state=status

    def resolve_project(self,project_id,access):
        return (
            ProjectProfile('life','LIFE','scope@1','v1',
                           allowed_source_refs=('start','contract','handoff')),
            ProjectState('life',self.state),
        )

    def list_sources(self,project_id,access):
        return (Source('handoff','R13','handoff','life',True,0,sha256(HANDOFF).hexdigest()),
                Source('start','R13','start','life',True,1,sha256(START).hexdigest()),
                Source('contract','R13','contract','life',True,2,sha256(CONTRACT).hexdigest()))

    def read_source(self,ref,revision,access):
        return {'handoff':HANDOFF,'start':START,'contract':CONTRACT}[ref]


def call(status=ProjectStatus.UNKNOWN):
    r=Request('req1','actor1','codex','cli','life')
    a=TrustedAccess('actor1',frozenset({'life'}),'codex')
    return discover_context(r,a,SourceRepo(status))


def test_discovery_reads_only_start_and_contract():
    output=call()
    assert output['action']=='RECONCILE_PROJECT_STATE'
    assert output['evidence_status']=='VERIFIED_READ'
    assert [s['ref'] for s in output['sources']]==['start','contract']
    assert all(s['revision']=='R13' for s in output['sources'])


def test_blocked_never_discloses():
    result=call(ProjectStatus.BLOCKED)
    assert result['sources']==[]
    assert result['action']=='BLOCKED'


def test_known_project_uses_normal_resume():
    result=call(ProjectStatus.INTERRUPTED)
    assert result['sources']==[]
    assert result['action']=='USE_NORMAL_CONTINUITY'


def test_wrong_actor_fails():
    r=Request('req1','actor1','codex','cli','life')
    a=TrustedAccess('actor2',frozenset({'life'}),'codex')
    import pytest
    with pytest.raises(PermissionError):
        discover_context(r,a,SourceRepo())
