from uuid import uuid4
import pytest
from life_mcp.policy import AccessDenied
from life_mcp.service_identity import ServiceAssertion,VerifiedSubject

KEY=b"a"*32

def setup(clock=lambda:1000):
    project=uuid4(); source=uuid4(); actor=uuid4()
    subject=VerifiedSubject(actor_id=actor,identity_provider="upstream-verified",session_id="sess1")
    service=ServiceAssertion(KEY,clock=clock)
    token=service.issue(subject=subject,project_id=project,
                        allowed_sources=frozenset({source}),policy_version="p1")
    return service,token,project,source,actor

def verify(service,token,project,source,actor):
    return service.verify(token,expected_project=project,
       trusted_policy_versions={project:"p1"},
       trusted_source_grants={(project,actor):frozenset({source})})

def test_signed_context():
    service,token,project,source,actor=setup()
    context=verify(service,token,project,source,actor)
    assert context.actor_id==actor
    assert context.project_authorized is True
    assert context.source_ids==frozenset({source})

def test_token_tamper_denied():
    service,token,project,source,actor=setup()
    head,sig=token.split(".")
    bad=head[:-1]+("A" if head[-1]!="A" else "B")+"."+sig
    with pytest.raises(AccessDenied):
        verify(service,bad,project,source,actor)

def test_expired_assertion_denied():
    mutable=[1000]
    service,token,project,source,actor=setup(clock=lambda:mutable[0])
    mutable[0]=1301
    with pytest.raises(AccessDenied,match="Expired"):
        verify(service,token,project,source,actor)

def test_cross_project_denied():
    service,token,project,source,actor=setup()
    with pytest.raises(AccessDenied,match="Project mismatch"):
        verify(service,token,uuid4(),source,actor)

def test_policy_drift_denied():
    service,token,project,source,actor=setup()
    with pytest.raises(AccessDenied,match="Stale policy"):
        service.verify(token,expected_project=project,
            trusted_policy_versions={project:"p2"},
            trusted_source_grants={(project,actor):frozenset({source})})

def test_source_acl_drift_denied():
    service,token,project,source,actor=setup()
    with pytest.raises(AccessDenied,match="Source scope denied"):
        service.verify(token,expected_project=project,
            trusted_policy_versions={project:"p1"},
            trusted_source_grants={(project,actor):frozenset({uuid4()})})

def test_actor_acl_drift_denied():
    service,token,project,source,actor=setup()
    with pytest.raises(AccessDenied,match="Source scope denied"):
        service.verify(token,expected_project=project,
            trusted_policy_versions={project:"p1"},
            trusted_source_grants={(project,uuid4()):frozenset({source})})

def test_wrong_key_and_audience_denied():
    service,token,project,source,actor=setup()
    other=ServiceAssertion(b"z"*32,clock=lambda:1000)
    with pytest.raises(AccessDenied):
        verify(other,token,project,source,actor)
    other=ServiceAssertion(KEY,audience="other",clock=lambda:1000)
    with pytest.raises(AccessDenied,match="audience"):
        verify(other,token,project,source,actor)

def test_short_key_and_oversized_ttl_rejected():
    with pytest.raises(ValueError):ServiceAssertion(b"weak")
    service,token,project,source,actor=setup()
    with pytest.raises(ValueError):
        service.issue(subject=VerifiedSubject(actor,"idp","sess"),project_id=project,
            allowed_sources=frozenset({source}),policy_version="p1",ttl_seconds=901)
