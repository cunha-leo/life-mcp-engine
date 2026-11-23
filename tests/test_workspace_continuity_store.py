from datetime import datetime, timezone
from uuid import UUID

import pytest

from life_mcp.workspace_continuity_store import (
    PostgresWorkspaceContinuity, WorkspaceGrant
)
from life_mcp.live_session_ports import (
    BoundActivityHistory, PostgresRecoveryReference, build_live_entry_ports
)


class FakeCursor:
    def __init__(self, rows):
        self.rows = list(rows)
        self.queries = []

    def execute(self, sql, args=None):
        self.queries.append((sql, args))
        if "SET TRANSACTION" not in sql:
            self.current = self.rows.pop(0) if self.rows else []

    def fetchone(self):
        return self.current[0] if self.current else None

    def fetchall(self):
        return self.current

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class FakeConnection:
    def __init__(self, cursor):
        self.cur=cursor

    def cursor(self):
        return self.cur

    def __enter__(self):
        return self

    def __exit__(self,*_):
        pass


def factory(*rows):
    cur=FakeCursor(rows)
    return lambda: FakeConnection(cur), cur


def grant(write=False, workspace="core.registry"):
    return WorkspaceGrant("actor-verified", "chatgpt",
                          frozenset({workspace}), write)


def test_scope_is_default_deny_for_read_and_write():
    read=grant()
    read.require("core.registry")
    with pytest.raises(PermissionError):
        read.require("ventures.upexflow")
    with pytest.raises(PermissionError):
        read.require("core.registry",write=True)
    grant(True).require("core.registry",write=True)


def test_history_returns_only_verified_scoped_rows():
    connect,cur=factory([(
        "e7d06175-0d6d-40e5-bbaa-5067e3b0672f","note","Checkpoint",
        ["drive:abc"],datetime(2026,11,23,tzinfo=timezone.utc)
    )])
    store=PostgresWorkspaceContinuity(connect)
    result=store.recent_verified(actor_id="actor-verified",
                                 project_id="core.registry",limit=5,grant=grant())
    assert len(result)==1 and result[0]["verified"]
    assert result[0]["ref"].startswith("life:workspace_activity:")
    sql, args=cur.queries[-1]
    assert "epistemic_state='verified'" in sql
    assert args == ("core.registry",5)
    with pytest.raises(PermissionError):
        store.recent_verified(actor_id="unverified",
                              project_id="core.registry",limit=5,grant=grant())


def test_catalogued_recovery_is_not_false_cryptographic_verification():
    connect,cur=factory([("R15:" + "a"*64, "b"*64, "CATALOGED")])
    result=PostgresRecoveryReference(connect,grant()).newest_verified(actor_id="actor-verified")
    assert result["version"]=="R15"
    assert result["status"]=="CATALOGED"
    assert result["verified"] is False
    assert result["digest"]=="b"*64
    with pytest.raises(PermissionError):
        PostgresRecoveryReference(connect,grant(workspace="knowledge.courses")).newest_verified(
            actor_id="actor-verified")


def test_handoff_does_not_claim_existing_data_without_records():
    connect,cur=factory([])
    result=PostgresWorkspaceContinuity(connect).latest_handoff(
        workspace_key="core.registry",grant=grant())
    assert result is None
    with pytest.raises(PermissionError):
        PostgresWorkspaceContinuity(connect).latest_handoff(
            workspace_key="ventures.upexflow",grant=grant())


def test_progress_never_selects_latest_other_adapter():
    connect,cur=factory([])
    result=PostgresWorkspaceContinuity(connect).start_full_progress(
        execution_id="self-exec",workspace_key="core.registry",grant=grant())
    assert result is None
    sql, params=cur.queries[-1]
    assert "adapter_id=%s AND execution_id=%s" in sql
    assert params==("core.registry","chatgpt","self-exec")


def test_append_activity_needs_authorization_evidence_and_idempotency():
    connect,cur=factory([("b7d6c380-1c92-4161-a8ec-77799d527452",)])
    store=PostgresWorkspaceContinuity(connect)
    with pytest.raises(PermissionError):
        store.append_activity(workspace_key="core.registry",grant=grant(),
                              execution_id="x",category="note",epistemic_state="verified",
                              summary="Example",evidence_refs=("drive:abc",),
                              idempotency_key="request-01234")
    ref=store.append_activity(workspace_key="core.registry",grant=grant(True),
                              execution_id="x",category="note",epistemic_state="verified",
                              summary="Example",evidence_refs=("drive:abc",),
                              idempotency_key="request-01234",evidence_verified=True)
    assert UUID(ref)
    assert "ON CONFLICT(idempotency_key) DO NOTHING" in cur.queries[0][0]


def test_handoff_rejects_missing_or_out_of_workspace_event():
    connect,cur=factory([("core.registry",)],[])
    store=PostgresWorkspaceContinuity(connect)
    with pytest.raises(PermissionError,match="unverified workspace events"):
        store.publish_handoff(
            workspace_key="core.registry",grant=grant(True),
            execution_id="x",summary="Completed",next_action="Continue",
            event_ids=("e7d06175-0d6d-40e5-bbaa-5067e3b0672f",),
            idempotency_key="test-handoff-1001")


def test_cannot_create_start_full_from_unknown_or_unapproved_workspace():
    connect,cur=factory()
    store=PostgresWorkspaceContinuity(connect)
    with pytest.raises(PermissionError):
        store.open_start_full(workspace_key="core.registry",grant=grant(True),
                              execution_id="x",protocol="v1.6",
                              source_fingerprint="verified-abc",
                              progress_folder_id="drive-folder-1234",
                              progress_folder_verified=True,policy_approved=True)
    with pytest.raises(PermissionError):
        store.open_start_full(workspace_key="core.registry",grant=grant(True),
                              execution_id="x",protocol="v1.6",
                              source_fingerprint="verified-abc",
                              progress_folder_id="drive-folder-1234",
                              progress_folder_verified=True,policy_approved=False,
                              newness_verified=True)


def test_bound_ports_require_trusted_grants():
    connect, _=factory()
    history,recovery=build_live_entry_ports(connect=connect,grant=grant())
    assert isinstance(history,BoundActivityHistory)
    assert isinstance(recovery,PostgresRecoveryReference)
    with pytest.raises(PermissionError):
        build_live_entry_ports(connect=connect,grant=WorkspaceGrant(
            "actor","chatgpt",frozenset()))

def test_knowledge_link_requires_both_workspace_grants_and_provenance():
    link_grant = WorkspaceGrant(
        "actor-verified","chatgpt",
        frozenset({"core.registry","knowledge.exploration.automation"}),True)
    connect,cur=factory([("f1d0b8b6-5a21-4d97-a579-44ee785056c9",)])
    store=PostgresWorkspaceContinuity(connect)
    with pytest.raises(PermissionError):
        store.create_knowledge_link(
            grant=grant(True),from_workspace="core.registry",
            to_workspace="knowledge.exploration.automation",
            execution_id="test",source_ref="drive:abc",
            relation_kind="references",epistemic_state="hypothesis",
            evidence_refs=("drive:abc",),idempotency_key="link-key-001")
    ref=store.create_knowledge_link(
        grant=link_grant,from_workspace="core.registry",
        to_workspace="knowledge.exploration.automation",
        execution_id="test",source_ref="drive:abc",
        relation_kind="references",epistemic_state="hypothesis",
        evidence_refs=("drive:abc",),idempotency_key="link-key-001")
    assert UUID(ref)


def test_verified_event_requires_source_readback():
    connect,cur=factory([("b7d6c380-1c92-4161-a8ec-77799d527452",)])
    store=PostgresWorkspaceContinuity(connect)
    with pytest.raises(PermissionError,match="readback"):
        store.append_activity(workspace_key="core.registry",grant=grant(True),
                              execution_id="x",category="note",epistemic_state="verified",
                              summary="Unproven",evidence_refs=("drive:abc",),
                              idempotency_key="request-9999")



def test_handoff_retrieval_marks_external_status_correctly():
    connect, _=factory([(
        "e7d06175-0d6d-40e5-bbaa-5067e3b0672f",1,
        "Checkpoint", "Continue", "f"*64, ["event:1"],
        datetime(2026,11,23,tzinfo=timezone.utc), "DB_ONLY"
    )])
    handoff=PostgresWorkspaceContinuity(connect).latest_handoff(
        workspace_key="core.registry",grant=grant())
    assert handoff["external_status"]=="DB_ONLY"
    assert handoff["digest"]=="f"*64
    assert handoff["next_action"]=="Continue"
