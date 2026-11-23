"""Trusted internal PostgreSQL ports for LIFE workspace continuity M3.3.

This adapter accepts only authorization supplied by a hosting service; it
never authenticates a model message, guesses a recent chat, or exposes an
unauthenticated HTTP/MCP writer. PostgreSQL role grants must be separately
provisioned and justified before use in production.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from uuid import UUID

from .start_full_progress import StartFullRun, VerifiedStage, STAGE_LIMITS


@dataclass(frozen=True)
class WorkspaceGrant:
    actor_id: str
    adapter_id: str
    allowed_workspaces: frozenset[str]
    allow_write: bool = False

    def require(self, workspace_key: str, *, write: bool = False) -> None:
        if not self.actor_id or not self.adapter_id:
            raise PermissionError("Authenticated identity is missing")
        if workspace_key not in self.allowed_workspaces:
            raise PermissionError("Workspace not independently authorized")
        if write and not self.allow_write:
            raise PermissionError("No standing write authorization")


class PostgresWorkspaceContinuity:
    def __init__(self, connect):
        self._connect = connect

    def recent_verified(self, *, actor_id: str, project_id: str,
                        limit: int, grant: WorkspaceGrant) -> list[dict]:
        grant.require(project_id)
        if grant.actor_id != actor_id:
            raise PermissionError("Actor mismatch")
        if not 1 <= limit <= 50:
            raise ValueError("Invalid history limit")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT event_id::text,category,summary,evidence_refs,recorded_at "
                    "FROM life.workspace_activity_journal "
                    "WHERE workspace_key=%s AND epistemic_state='verified' "
                    "AND jsonb_array_length(evidence_refs)>0 "
                    "ORDER BY recorded_at DESC,event_id DESC LIMIT %s",
                    (project_id,limit),
                )
                rows=cur.fetchall()
        return [
            {"project_id":project_id,"ref":"life:workspace_activity:"+r[0],
             "event_id":r[0],"category":r[1],"summary":r[2],
             "evidence_refs":r[3],"recorded_at":r[4].isoformat(),
             "verified":True} for r in rows
        ]

    def latest_handoff(self, *, workspace_key: str,
                       grant: WorkspaceGrant) -> dict | None:
        grant.require(workspace_key)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT checkpoint_id::text,version,summary,next_action,"
                    "checkpoint_digest,event_ids,recorded_at,external_status "
                    "FROM life.workspace_context_handoffs WHERE workspace_key=%s "
                    "ORDER BY version DESC LIMIT 1",(workspace_key,))
                row=cur.fetchone()
        if row is None:
            return None
        return {"workspace_key":workspace_key,"ref":"life:handoff:"+row[0],
                "version":row[1],"summary":row[2],"next_action":row[3],
                "digest":row[4].strip(),"event_ids":row[5],
                "recorded_at":row[6].isoformat(),
                "external_status":row[7]}

    def start_full_progress(self, *, execution_id: str, workspace_key: str,
                            grant: WorkspaceGrant) -> dict | None:
        grant.require(workspace_key)
        if not execution_id:
            raise ValueError("Trusted execution ID is required")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT run_id::text,adapter_id,protocol_version,scope_fingerprint,"
                    "progress_folder_id,state FROM life.workspace_start_full_runs "
                    "WHERE workspace_key=%s AND adapter_id=%s AND execution_id=%s",
                    (workspace_key,grant.adapter_id,execution_id))
                run=cur.fetchone()
                if run is None:
                    return None
                cur.execute(
                    "SELECT stage_number,checkpoint_file_id,checkpoint_sha256,"
                    "source_fingerprint,source_refs FROM life.workspace_start_full_receipts "
                    "WHERE run_id=%s::uuid ORDER BY stage_number",(run[0],))
                receipts=cur.fetchall()
        limit=STAGE_LIMITS[run[2]]
        stages=[{"stage":r[0],"checkpoint_file_id":r[1],
                 "checkpoint_digest":r[2].strip(),"fingerprint":r[3],
                 "source_refs":r[4]} for r in receipts]
        if [s["stage"] for s in stages] != list(range(1,len(stages)+1)):
            raise ValueError("Corrupted Start-Full stage sequence")
        return {"run_id":run[0],"workspace_key":workspace_key,
                "adapter_id":run[1],"execution_id":execution_id,
                "protocol":run[2],"source_fingerprint":run[3],
                "progress_folder_id":run[4],"state":run[5],
                "completed_stage":len(stages),
                "next_stage":len(stages)+1 if len(stages)<limit else None,
                "receipts":stages}

    def append_activity(self, *, workspace_key: str, grant: WorkspaceGrant,
                        execution_id: str, category: str, epistemic_state: str,
                        summary: str, evidence_refs: tuple[str,...],
                        idempotency_key: str, session_ref: str | None = None,
                        evidence_verified: bool = False) -> str:
        grant.require(workspace_key,write=True)
        if not execution_id or not evidence_refs:
            raise ValueError("Execution and evidence required")
        if epistemic_state == "verified" and not evidence_verified:
            raise PermissionError("Verified event requires source readback proof")
        if not idempotency_key or len(idempotency_key)<8:
            raise ValueError("Idempotency key required")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO life.workspace_activity_journal "
                    "(workspace_key,adapter_id,execution_id,session_ref,category,"
                    "epistemic_state,summary,evidence_refs,idempotency_key) "
                    "VALUES(%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) "
                    "ON CONFLICT(idempotency_key) DO NOTHING RETURNING event_id::text",
                    (workspace_key,grant.adapter_id,execution_id,session_ref,category,
                     epistemic_state,summary,json.dumps(evidence_refs),
                     idempotency_key))
                inserted=cur.fetchone()
                if inserted:
                    return inserted[0]
                cur.execute(
                    "SELECT event_id::text,workspace_key,adapter_id,execution_id,"
                    "category,epistemic_state,summary,evidence_refs,session_ref "
                    "FROM life.workspace_activity_journal WHERE idempotency_key=%s",
                    (idempotency_key,))
                existing=cur.fetchone()
                expected=(workspace_key,grant.adapter_id,execution_id,category,
                          epistemic_state,summary,list(evidence_refs),session_ref)
                if not existing or tuple(existing[1:])!=expected:
                    raise ValueError("Activity idempotency conflict")
                return existing[0]

    def record_stage(self, *, grant: WorkspaceGrant, run: StartFullRun,
                     run_id: UUID, receipt: VerifiedStage,
                     source_readback_confirmed: bool) -> int:
        grant.require(run.workspace_key,write=True)
        if grant.adapter_id!=run.adapter_id or receipt.execution_id!=run.execution_id:
            raise PermissionError("Stage adapter/execution mismatch")
        if not source_readback_confirmed:
            raise PermissionError("Source and checkpoint readback required")
        # Verify stage ordering locally, then again in the DB in one transaction.
        run.record(receipt)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT life.record_start_full_receipt("
                    "%s::uuid,%s::smallint,%s,%s,%s,%s::jsonb)",
                    (str(run_id),receipt.stage,receipt.checkpoint_ref,
                     receipt.checkpoint_digest,receipt.source_fingerprint,
                     json.dumps(receipt.source_refs)))
                return int(cur.fetchone()[0])

    def open_start_full(self, *, workspace_key: str, grant: WorkspaceGrant,
                        execution_id: str, protocol: str, source_fingerprint: str,
                        progress_folder_id: str, progress_folder_verified: bool,
                        policy_approved: bool, newness_verified: bool = False,
                        explicit_start_full_approved: bool = False) -> str:
        grant.require(workspace_key,write=True)
        if not (progress_folder_verified and policy_approved and
                (newness_verified or explicit_start_full_approved)):
            raise PermissionError("Verified folder and newness or explicit Start-Full permission required")
        if protocol not in STAGE_LIMITS or not execution_id or not source_fingerprint:
            raise ValueError("Invalid protocol or execution evidence")
        if not progress_folder_id or len(progress_folder_id)<8:
            raise ValueError("Progress folder ID is required")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO life.workspace_start_full_runs "
                    "(workspace_key,adapter_id,execution_id,protocol_version,"
                    "scope_fingerprint,progress_folder_id) "
                    "VALUES(%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT(adapter_id,execution_id) DO NOTHING RETURNING run_id::text",
                    (workspace_key,grant.adapter_id,execution_id,protocol,
                     source_fingerprint,progress_folder_id))
                inserted=cur.fetchone()
                if inserted:
                    return inserted[0]
                cur.execute(
                    "SELECT run_id::text,workspace_key,protocol_version,"
                    "scope_fingerprint,progress_folder_id "
                    "FROM life.workspace_start_full_runs "
                    "WHERE adapter_id=%s AND execution_id=%s FOR UPDATE",
                    (grant.adapter_id,execution_id))
                old=cur.fetchone()
                if not old or tuple(old[1:])!=(
                        workspace_key,protocol,source_fingerprint,progress_folder_id):
                    raise ValueError("Execution idempotency collision")
                return old[0]

    def publish_handoff(self, *, workspace_key: str, grant: WorkspaceGrant,
                        execution_id: str, summary: str, next_action: str,
                        event_ids: tuple[str,...],idempotency_key: str) -> dict:
        from hashlib import sha256
        grant.require(workspace_key,write=True)
        if not execution_id or not summary.strip() or not next_action.strip() or not event_ids:
            raise ValueError("Incomplete handoff")
        if not idempotency_key or len(idempotency_key)<8:
            raise ValueError("Handoff idempotency key is required")
        if len(set(event_ids)) != len(event_ids):
            raise ValueError("Duplicate event reference")
        event_ids = tuple(str(UUID(e)) for e in event_ids)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT workspace_key FROM life.workspace_registry "
                    "WHERE workspace_key=%s FOR UPDATE",(workspace_key,))
                if not cur.fetchone():
                    raise ValueError("Canonical workspace does not exist")
                cur.execute(
                    "SELECT checkpoint_id::text,workspace_key,adapter_id,execution_id,"
                    "summary,next_action,event_ids,version,checkpoint_digest "
                    "FROM life.workspace_context_handoffs WHERE idempotency_key=%s",
                    (idempotency_key,))
                existing=cur.fetchone()
                if existing:
                    if tuple(existing[1:7])!=(
                        workspace_key,grant.adapter_id,execution_id,
                        summary,next_action,list(event_ids)):
                        raise ValueError("Handoff idempotency collision")
                    return {"checkpoint_id":existing[0],"version":existing[7],
                            "digest":existing[8].strip(),"idempotent":True}
                cur.execute(
                    "SELECT event_id::text FROM life.workspace_activity_journal "
                    "WHERE workspace_key=%s AND event_id=ANY(%s::uuid[]) "
                    "AND jsonb_array_length(evidence_refs)>0",
                    (workspace_key,list(event_ids)))
                found={row[0] for row in cur.fetchall()}
                if found!=set(event_ids):
                    raise PermissionError("Handoff references unverified workspace events")
                cur.execute(
                    "SELECT version,checkpoint_digest,summary,next_action,event_ids,"
                    "adapter_id,execution_id,checkpoint_id::text "
                    "FROM life.workspace_context_handoffs "
                    "WHERE workspace_key=%s ORDER BY version DESC LIMIT 1 FOR UPDATE",
                    (workspace_key,))
                previous=cur.fetchone()
                if previous and (
                    previous[2],previous[3],tuple(previous[4]),
                    previous[5],previous[6]) == (
                        summary,next_action,event_ids,grant.adapter_id,execution_id):
                    return {"checkpoint_id":previous[7],"version":previous[0],
                            "digest":previous[1].strip(),"idempotent":True}
                version=previous[0]+1 if previous else 1
                prior=previous[1].strip() if previous else None
                payload=json.dumps(
                    {"workspace":workspace_key,"previous":prior,"events":event_ids,
                     "summary":summary,"next":next_action},sort_keys=True,
                    separators=(",",":"),ensure_ascii=False).encode()
                digest=sha256(payload).hexdigest()
                # Same content in an immutable checkpoint is idempotent.
                cur.execute(
                    "SELECT checkpoint_id::text,version FROM life.workspace_context_handoffs "
                    "WHERE workspace_key=%s AND checkpoint_digest=%s",
                    (workspace_key,digest))
                old=cur.fetchone()
                if old:
                    return {"checkpoint_id":old[0],"version":old[1],
                            "digest":digest,"idempotent":True}
                cur.execute(
                    "INSERT INTO life.workspace_context_handoffs "
                    "(workspace_key,version,adapter_id,execution_id,previous_digest,"
                    "checkpoint_digest,summary,next_action,event_ids,idempotency_key) "
                    "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) "
                    "RETURNING checkpoint_id::text",
                    (workspace_key,version,grant.adapter_id,execution_id,prior,
                     digest,summary,next_action,json.dumps(event_ids),idempotency_key))
                checkpoint_id=cur.fetchone()[0]
                return {"checkpoint_id":checkpoint_id,"version":version,
                        "digest":digest,"idempotent":False}


    def create_knowledge_link(self, *, grant: WorkspaceGrant,
                              from_workspace: str, to_workspace: str,
                              execution_id: str, source_ref: str,
                              relation_kind: str, epistemic_state: str,
                              evidence_refs: tuple[str, ...],
                              idempotency_key: str) -> str:
        grant.require(from_workspace,write=True)
        grant.require(to_workspace,write=True)
        if relation_kind not in {
                "references","inspired_by","supports","contradicts","derived_from"}:
            raise ValueError("Invalid knowledge relationship")
        if epistemic_state not in {
                "source","hypothesis","approved","implemented","verified"}:
            raise ValueError("Invalid epistemic state")
        if (not execution_id or not source_ref or not evidence_refs
                or len(idempotency_key)<8):
            raise ValueError("Knowledge link provenance missing")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO life.workspace_knowledge_links "
                    "(from_workspace_key,to_workspace_key,source_ref,relation_kind,"
                    "epistemic_state,evidence_refs,idempotency_key) "
                    "VALUES(%s,%s,%s,%s,%s,%s::jsonb,%s) "
                    "ON CONFLICT(idempotency_key) DO NOTHING RETURNING link_id::text",
                    (from_workspace,to_workspace,source_ref,relation_kind,
                     epistemic_state,json.dumps(evidence_refs),idempotency_key))
                result=cur.fetchone()
                if result:
                    return result[0]
                cur.execute(
                    "SELECT link_id::text,from_workspace_key,to_workspace_key,"
                    "source_ref,relation_kind,epistemic_state,evidence_refs "
                    "FROM life.workspace_knowledge_links WHERE idempotency_key=%s",
                    (idempotency_key,))
                old=cur.fetchone()
                if not old or tuple(old[1:])!=(
                        from_workspace,to_workspace,source_ref,relation_kind,
                        epistemic_state,list(evidence_refs)):
                    raise ValueError("Knowledge link idempotency collision")
                return old[0]

