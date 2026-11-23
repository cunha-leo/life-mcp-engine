"""M2.2 internal Activity Ledger gateway.

This module is intentionally NOT registered as an MCP tool. It is only usable
from trusted server-side code with an authorization explicitly granted by
the caller after authenticating its client.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from .contracts import Operation, ProjectProfile
from .persistence import LifeStore
from .policy import Authorization, PermissionGuard, AccessDenied


@dataclass(frozen=True, slots=True)
class VerifiedActivityContext:
    """Server-issued context. Do not construct from client request bodies."""

    project: ProjectProfile
    actor_id: UUID
    approved_by_server: bool
    authorization: Authorization


class ActivityLedger:
    def __init__(self, store: LifeStore | None = None) -> None:
        self.store = store if store is not None else LifeStore()
        self.guard = PermissionGuard()

    def record(
        self,
        *,
        context: VerifiedActivityContext,
        operation_kind: str,
        event_type: str,
        request_key: str,
        idempotency_key: str,
        payload: dict | None = None,
    ) -> UUID:
        if not context.approved_by_server:
            raise AccessDenied("Server-issued authorization was not confirmed")
        auth = context.authorization
        if auth.operation is not Operation.RECORD_ACTIVITY:
            raise AccessDenied("Incorrect operation authorization")
        if auth.actor_id != str(context.actor_id):
            raise AccessDenied("Actor identity mismatch")
        self.guard.require(context.project, auth)
        return self.store.record_activity(
            project_id=UUID(context.project.project_id),
            actor_id=context.actor_id,
            policy_version=context.project.policy_version,
            operation_kind=operation_kind,
            event_type=event_type,
            request_key=request_key,
            idempotency_key=idempotency_key,
            payload=payload,
        )
