from hashlib import sha256

from life_mcp.contracts import ProjectProfile,ProjectState,ProjectStatus
from life_mcp.continuity_runtime import Request,Source
from life_mcp.continuity_service import TrustedAccess
from life_mcp.continuity_gateway import prepare_continuity

DATA=b'# Verified START'
HANDOFF=b'# Verified handoff'


class Repo:
    def __init__(self,state):
        self.state=state

    def resolve_project(self,project_id,access):
        return (ProjectProfile('life','LIFE','scope@1','v1',
                              allowed_source_refs=('start','handoff')),
                ProjectState('life',self.state,latest_checkpoint_ref='ckpt'))

    def list_sources(self,project_id,access):
        return (
            Source('start','R13','start','life',True,1,sha256(DATA).hexdigest()),
            Source('handoff','R13','handoff','life',True,2,sha256(HANDOFF).hexdigest())
        )

    def read_source(self,ref,revision,access):
        return {'start':DATA,'handoff':HANDOFF}[ref]


def call(state):
    request=Request('r','actor','openai-chat','chat','life')
    access=TrustedAccess('actor',frozenset({'life'}),'openai-chat')
    return prepare_continuity(request,access,Repo(state))


def test_unknown_state_discovers_safe_docs():
    result=call(ProjectStatus.UNKNOWN)
    assert result['mode']=='DISCOVERY'
    assert result['action']=='RECONCILE_PROJECT_STATE'
    assert [s['ref'] for s in result['sources']]==['start']
    assert result['state_verified'] is False


def test_in_progress_state_loads_full_context():
    result=call(ProjectStatus.IN_PROGRESS)
    assert result['mode']=='CONTINUITY'
    assert result['action']=='RESUME'
    assert [s['ref'] for s in result['sources']]==['start','handoff']


def test_new_project_does_not_start_full():
    result=call(ProjectStatus.NEW)
    assert result['action']=='OFFER_START_FULL_WITH_EXPLICIT_AUTHORIZATION'
    assert result['mode']=='CONTINUITY'


def test_blocked_does_not_disclose():
    result=call(ProjectStatus.BLOCKED)
    assert result['action']=='BLOCKED'
    assert result['sources']==[]
