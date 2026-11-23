from dataclasses import dataclass

import pytest

from life_mcp.continuity_service import TrustedAccess
from life_mcp.launchpad_entry import EntryAction, HostCapabilities
from life_mcp.session_entry import SessionEntryRequest, enter_life_session


def request(*, project=None, message="", selected=None):
    return SessionEntryRequest("req-001", "session-abc", "actor-verified", "chatgpt",
                               "chat", project, message, selected)


def access():
    return TrustedAccess("actor-verified", frozenset({"core.registry"}), "chatgpt")


def host():
    return HostCapabilities("chatgpt", True, False, False, True)


class NoRepository:
    def resolve_project(self, *a, **kw):
        raise AssertionError("Unexpected project lookup")
    def list_sources(self, *a, **kw):
        raise AssertionError("Unexpected source read")


class Recovery:
    def __init__(self, candidate):
        self.candidate = candidate
    def newest_verified(self, *, actor_id):
        assert actor_id == "actor-verified"
        return self.candidate


class History:
    def recent_verified(self, *, actor_id, project_id, limit):
        assert actor_id == "actor-verified"
        assert limit == 5
        return [
            {"verified": True, "project_id": project_id, "ref": "event:latest",
             "summary": "Retomar curso"},
            {"verified": True, "project_id": "other-workspace", "ref": "event:cross"},
            {"verified": False, "project_id": project_id, "ref": "event:unverified"},
        ]


def enter(req, **kw):
    return enter_life_session(request=req, access=access(), capabilities=host(),
                              repository=NoRepository(), **kw)


def test_free_message_does_not_force_form():
    result = enter(request(message="Vou falar sobre um assunto qualquer"))
    assert result["mode"] == "FREE_MESSAGE"
    assert result["next"] == "HANDLE_FREE_MESSAGE_NO_FORCED_FORM"
    assert result["view"]["free_message_enabled"]
    assert not result["view"]["auto_open_guaranteed"]
    assert not result["start_full_executed"]


def test_natural_and_visual_recovery_select_same_route():
    verified = Recovery({"verified":True, "ref":"drive:r15", "version":"R15",
                         "digest":"a"*64})
    text = enter(request(message="Leia o último pacote R"), recovery=verified)
    ui = enter(request(selected=EntryAction.LAST_RECOVERY), recovery=verified)
    assert text["mode"] == ui["mode"] == "LAST_RECOVERY"
    assert text["sources"] == ui["sources"] == [{
        "ref":"drive:r15","version":"R15","digest":"a"*64}]
    assert text["evidence_status"]=="VERIFIED_REFERENCE"


def test_no_recovery_proof_means_no_claim():
    result = enter(request(message="Leia o R15"), recovery=Recovery({
        "verified":False,"ref":"drive:r15","version":"R15"}))
    assert result["sources"] == []
    assert result["next"] == "RESOLVE_RECOVERY_MANIFEST"


def test_last_activity_requires_project_and_filters_scope():
    result = enter(request(project="core.registry",message="Onde paramos?"),
                   history=History())
    assert result["sources"] == [{
        "verified":True, "project_id":"core.registry",
        "ref":"event:latest","summary":"Retomar curso"}]


def test_start_full_is_not_executed_from_launchpad():
    result = enter(request(project="core.registry", message="Start-Full"))
    assert result["next"]=="VALIDATE_NEWNESS_POLICY_AND_E1_E11_PROGRESS"
    assert result["start_full_executed"] is False
    assert result["write_performed"] is False


def test_untrusted_scope_and_identity_are_rejected():
    with pytest.raises(PermissionError):
        enter(request(project="ventures.private",message="Onde paramos?"),
              history=History())
    with pytest.raises(PermissionError):
        enter_life_session(
            request=request(message="Onde paramos?"),
            access=TrustedAccess("another-actor",frozenset({"core.registry"}),"chatgpt"),
            capabilities=host(), repository=NoRepository())
