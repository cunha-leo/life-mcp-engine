"""Permission Guard — explicit scope and deny-by-default authorization."""
from __future__ import annotations

from dataclasses import dataclass
from .contracts import Operation, ProjectProfile


class AccessDenied(PermissionError):
    """Requested operation is not authorized by the current project scope."""


@dataclass(frozen=True, slots=True)
class Authorization:
    actor_id: str
    operation: Operation
    project_id: str
    resource_ref: str | None = None
    approved: bool = False


class PermissionGuard:
    def require(self, profile: ProjectProfile, auth: Authorization) -> None:
        if not auth.actor_id or profile.project_id != auth.project_id:
            raise AccessDenied("Unknown actor or project mismatch")
        if auth.resource_ref:
            if auth.resource_ref in profile.denied_source_refs:
                raise AccessDenied("Source explicitly denied")
            if auth.resource_ref not in profile.allowed_source_refs:
                raise AccessDenied("Source not listed in allowed scope")
        if auth.operation is Operation.READ_CONTEXT:
            if not auth.resource_ref:
                raise AccessDenied("Context reads require an explicit source ref")
            return
        if auth.operation is Operation.READ_STATUS:
            return
        if auth.operation is Operation.RECORD_ACTIVITY:
            if auth.resource_ref:
                raise AccessDenied("Activity registration requires project scope, not document scope")
            if not auth.approved:
                raise AccessDenied("Explicit approval required to record an activity")
            return
        # Document writes, checkpoints, and Start-Full remain disabled.
        raise AccessDenied("Operation unavailable in this phase regardless of requested approval")
