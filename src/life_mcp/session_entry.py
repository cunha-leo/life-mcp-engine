"""Trusted, read-only LIFE Launchpad session orchestration.

One state machine entry for UI or natural language. No automatic ChatGPT
opening is implied; hosting adapters must invoke it at a supported lifecycle
hook. All personal facts come from already-authorized, verified repository ports.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol

from .continuity_gateway import prepare_continuity
from .continuity_runtime import Request
from .continuity_service import CanonicalRepository, TrustedAccess
from .launchpad_entry import EntryAction, HostCapabilities, parse_entry, present_launchpad


class SessionHistory(Protocol):
    def recent_verified(self, *, actor_id: str, project_id: str,
                        limit: int) -> list[dict]: ...


class HandoffIndex(Protocol):
    def latest_for_workspace(self, *, actor_id: str,
                             workspace_key: str) -> dict | None: ...


class RecoveryIndex(Protocol):
    def newest_verified(self, *, actor_id: str) -> dict | None: ...


@dataclass(frozen=True)
class SessionEntryRequest:
    request_id: str
    session_id: str
    actor_id: str
    adapter_id: str
    surface: str
    project_id: str | None
    message: str = ""
    selected: EntryAction | None = None


def enter_life_session(
    *,
    request: SessionEntryRequest,
    access: TrustedAccess,
    capabilities: HostCapabilities,
    repository: CanonicalRepository,
    history: SessionHistory | None = None,
    recovery: RecoveryIndex | None = None,
    handoffs: HandoffIndex | None = None,
    verified_summary: str | None = None,
) -> dict:
    """Return provenance-aware navigation; never assert unavailable histories."""
    if (not request.request_id or not request.session_id
            or not request.actor_id or not request.adapter_id):
        raise ValueError("Missing correlated session identity")
    if (request.actor_id != access.actor_id or request.adapter_id != access.adapter_id
            or request.adapter_id != capabilities.adapter_id):
        raise PermissionError("Trusted adapter identity mismatch")

    intent = parse_entry(message=request.message, selected=request.selected,
                         workspace_hint=request.project_id)
    view = present_launchpad(capabilities, verified_summary=verified_summary)
    result = {
        "contract": "life.launchpad.entry.v1",
        "request_id": request.request_id,
        "session_id": request.session_id,
        "mode": intent.action.value,
        "route_source": intent.source,
        "view": asdict(view),
        "evidence_status": "UNAVAILABLE",
        "sources": [],
        "next": "RESOLVE_CONTEXT",
        "write_performed": False,
        "start_full_executed": False,
    }

    if intent.action is EntryAction.LAST_RECOVERY:
        candidate = recovery.newest_verified(actor_id=access.actor_id) if recovery else None
        if candidate and candidate.get("verified") is True and candidate.get("ref"):
            result.update(evidence_status="VERIFIED_REFERENCE", sources=[{
                "ref": candidate["ref"],
                "version": candidate.get("version"),
                "digest": candidate.get("digest"),
            }], next="READ_RECOVERY_HANDOFF_WITH_SCOPE")
        elif candidate and candidate.get("ref") and candidate.get("status") == "CATALOGED":
            # A catalogue record alone never constitutes a verified ZIP/read.
            result["latest_recovery_hint"] = {
                "ref": candidate["ref"], "version": candidate.get("version"),
                "digest": candidate.get("digest"), "status": "CATALOGED"
            }
            result["next"] = "VERIFY_RECOVERY_MANIFEST_THEN_READ"
        else:
            result["next"] = "RESOLVE_RECOVERY_MANIFEST"
        return result

    project_id = request.project_id
    if intent.action is EntryAction.AREA_CONTEXT and not project_id:
        result["next"] = "SELECT_AUTHORIZED_WORKSPACE"
        return result
    if project_id is not None and project_id not in access.authorized_projects:
        raise PermissionError("Workspace not authorized")

    if intent.action is EntryAction.LAST_ACTIVITY:
        if not project_id or not history:
            result["next"] = "RESOLVE_PROJECT_AND_ACTIVITY_LEDGER"
            return result
        events = history.recent_verified(actor_id=access.actor_id,
                                         project_id=project_id, limit=5)
        # Never treat unverified entries or generic, unrelated activity as context.
        evidence = [e for e in events if e.get("verified") is True
                    and e.get("project_id") == project_id and e.get("ref")]
        result.update(sources=evidence, evidence_status=(
            "VERIFIED_REFERENCE" if evidence else "UNAVAILABLE"),
            next="PRESENT_LAST_ACTIVITY" if evidence else "RECONCILE_ACTIVITY_LEDGER")
        return result

    if intent.action is EntryAction.STATUS:
        result["next"] = "VERIFY_PROJECT_STATE"
        return result

    if intent.action is EntryAction.BRANCH:
        result["next"] = "AUTHORIZE_BRANCH_CREATION"
        return result

    # START_FULL isn't executed by entering the UI or issuing an unverified text command.
    if intent.action is EntryAction.START_FULL:
        result["next"] = "VALIDATE_NEWNESS_POLICY_AND_E1_E12_PROGRESS"
        return result

    if intent.action in (EntryAction.RECONCILE,):
        result["next"] = "RECONCILE_PROJECT_STATE"
        return result

    # A per-workspace handoff can restore continuity even when the old
    # project-level state table has no branch yet. DB_ONLY is explicitly
    # weaker than an externally read-back-verified checkpoint.
    if intent.action in (EntryAction.RESUME, EntryAction.AUTO) and project_id and handoffs:
        checkpoint = handoffs.latest_for_workspace(
            actor_id=access.actor_id, workspace_key=project_id
        )
        if checkpoint and checkpoint.get("workspace_key") == project_id and checkpoint.get("ref"):
            status = checkpoint.get("external_status")
            if status not in ("DB_ONLY", "EXTERNAL_VERIFIED"):
                raise ValueError("Invalid handoff verification status")
            result.update(
                handoff={
                    "ref": checkpoint["ref"],
                    "version": checkpoint.get("version"),
                    "digest": checkpoint.get("digest"),
                    "summary": checkpoint.get("summary"),
                    "next_action": checkpoint.get("next_action"),
                    "external_status": status,
                },
                evidence_status="EXTERNAL_VERIFIED" if status=="EXTERNAL_VERIFIED"
                                else "DB_ONLY",
                next="PRESENT_VERIFIED_HANDOFF" if status=="EXTERNAL_VERIFIED"
                     else "PRESENT_DB_HANDOFF_WITH_VERIFICATION_WARNING",
                continuity_action="RESUME_CONTEXT",
            )
            return result

    if intent.action is EntryAction.FREE_MESSAGE and not project_id:
        result["next"] = "HANDLE_FREE_MESSAGE_NO_FORCED_FORM"
        return result

    continuity = prepare_continuity(
        Request(request_id=request.request_id, actor_id=request.actor_id,
                adapter_id=request.adapter_id, surface=request.surface,
                project_id=project_id), access, repository
    )
    result.update(
        evidence_status=continuity.get("evidence_status", "UNAVAILABLE"),
        sources=continuity.get("sources", []),
        next=continuity.get("next", "RESOLVE_CONTEXT"),
        continuity_action=continuity.get("action"),
    )
    return result
