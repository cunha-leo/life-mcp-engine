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
    assert result["next"]=="VALIDATE_NEWNESS_POLICY_AND_E1_E12_PROGRESS"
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


class Handoffs:
    def latest_for_workspace(self, *, actor_id, workspace_key):
        assert actor_id == "actor-verified"
        return {
            "workspace_key": workspace_key,
            "ref": "life:handoff:abc",
            "version": 1,
            "digest": "a"*64,
            "summary": "M3.3 installed, adapter still pending",
            "next_action": "Validate authenticated adapter",
            "external_status": "DB_ONLY",
        }


def test_resume_finds_scoped_db_handoff_without_claiming_external_readback():
    outcome=enter(request(project="core.registry",message="Vamos retomar"),
                  handoffs=Handoffs())
    assert outcome["mode"] == "RESUME"
    assert outcome["handoff"]["summary"].startswith("M3.3")
    assert outcome["evidence_status"] == "DB_ONLY"
    assert outcome["next"] == "PRESENT_DB_HANDOFF_WITH_VERIFICATION_WARNING"
    assert not outcome["write_performed"] and not outcome["start_full_executed"]


def test_resume_is_not_allowed_to_read_another_workspace():
    with pytest.raises(PermissionError):
        enter(request(project="ventures.upexflow",message="Retomar"),handoffs=Handoffs())


def test_resume_invalid_checkpoint_status_fails_closed():
    class Tampered:
        def latest_for_workspace(self,*,actor_id,workspace_key):
            return {"workspace_key":workspace_key,"ref":"life:abc",
                    "external_status":"INVENTED"}
    with pytest.raises(ValueError,match="Invalid handoff"):
        enter(request(project="core.registry",message="Continuar"),handoffs=Tampered())


def test_external_verified_handoff_is_distinct_from_db_only():
    class Verified(Handoffs):
        def latest_for_workspace(self,*,actor_id,workspace_key):
            value=super().latest_for_workspace(actor_id=actor_id,workspace_key=workspace_key)
            return {**value,"external_status":"EXTERNAL_VERIFIED"}
    result=enter(request(project="core.registry",selected=EntryAction.RESUME),handoffs=Verified())
    assert result["evidence_status"]=="EXTERNAL_VERIFIED"
    assert result["next"]=="PRESENT_VERIFIED_HANDOFF"
