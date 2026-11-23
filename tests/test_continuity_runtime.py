import pytest
from life_mcp.contracts import ProjectProfile, ProjectState, ProjectStatus
from life_mcp.continuity_runtime import Request, Source, build_plan
from life_mcp.policy import AccessDenied

P = ProjectProfile('life','LIFE','scope@1','v1',allowed_source_refs=('start','handoff'))
R = Request('req1','actor1','openai-chat','chat','life')
S = (Source('handoff','v1','handoff','life',True,2), Source('start','v2','start','life',True,1),
     Source('secret','v1','raw','life',True,0), Source('start','v3','start','other',True))

def plan(status):
    return build_plan(R,verified_actor='actor1',allowed_projects=frozenset({'life'}),
                      profile=P,state=ProjectState('life',status,latest_checkpoint_ref='handoff'),sources=S)

def test_resume_scoped():
    a=plan(ProjectStatus.INTERRUPTED)
    assert a['action']=='RESUME'
    assert [s['ref'] for s in a['sources']]==['start','handoff']
    assert a['verified'] is False

def test_unknown_not_new():
    assert plan(ProjectStatus.UNKNOWN)['action']=='RESOLVE_PROJECT'
    assert build_plan(R,verified_actor='actor1',allowed_projects=frozenset())['action']=='RESOLVE_PROJECT'

def test_start_full_not_implicit():
    assert plan(ProjectStatus.NEW)['action']=='OFFER_START_FULL_WITH_EXPLICIT_AUTHORIZATION'

def test_resume_partial():
    p=build_plan(R,verified_actor='actor1',allowed_projects=frozenset({'life'}),profile=P,
                 state=ProjectState('life',ProjectStatus.INTERRUPTED,bootstrap_execution_id='part1'))
    assert p['action']=='RESUME_START_FULL_FROM_VERIFIED_STAGE'

def test_stale_reconcile():
    assert plan(ProjectStatus.STALE)['action']=='RECONCILE'

def test_blocked():
    assert plan(ProjectStatus.BLOCKED)['action']=='BLOCKED'

def test_actor_denied():
    with pytest.raises(AccessDenied):
        build_plan(R,verified_actor='fake',allowed_projects=frozenset({'life'}),profile=P,state=ProjectState('life'))

def test_project_denied():
    with pytest.raises(AccessDenied):
        build_plan(R,verified_actor='actor1',allowed_projects=frozenset(),profile=P,state=ProjectState('life'))

def test_bad_limit():
    with pytest.raises(ValueError):
        build_plan(Request('r','a','adapter','chat',limit=21),verified_actor='a',allowed_projects=frozenset())

def test_blocked_discloses_no_sources_or_next_operations():
    result=plan(ProjectStatus.BLOCKED)
    assert result['sources']==[] and result['next']==[]
    assert result['checkpoint'] is None

def test_unknown_discloses_no_context():
    result=plan(ProjectStatus.UNKNOWN)
    assert result['sources']==[] and result['checkpoint'] is None
