"""Bound PostgreSQL ports for a trusted LIFE Launchpad host adapter.

No model-side credential discovery, unrestricted workspace search or implicit
access to previous conversations. The adapter injects independently verified
actor identity and WorkspaceGrant.
"""
from __future__ import annotations

from dataclasses import dataclass

from .workspace_continuity_store import PostgresWorkspaceContinuity, WorkspaceGrant


@dataclass(frozen=True)
class BoundActivityHistory:
    store: PostgresWorkspaceContinuity
    grant: WorkspaceGrant

    def recent_verified(self, *, actor_id: str, project_id: str,
                        limit: int) -> list[dict]:
        return self.store.recent_verified(
            actor_id=actor_id, project_id=project_id,
            limit=limit, grant=self.grant
        )


@dataclass(frozen=True)
class BoundHandoffIndex:
    store: PostgresWorkspaceContinuity
    grant: WorkspaceGrant

    def latest_for_workspace(self, *, actor_id: str,
                             workspace_key: str) -> dict | None:
        if actor_id != self.grant.actor_id:
            raise PermissionError("Actor mismatch")
        return self.store.latest_handoff(
            workspace_key=workspace_key, grant=self.grant
        )


class PostgresRecoveryReference:
    """Latest catalogued R is a discovery hint, never 'verified' content."""

    def __init__(self, connect, grant: WorkspaceGrant):
        self._connect = connect
        self._grant = grant

    def newest_verified(self, *, actor_id: str) -> dict | None:
        self._grant.require("core.registry")
        if actor_id != self._grant.actor_id:
            raise PermissionError("Actor mismatch")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT recovery_key,manifest_sha256,status FROM "
                    "life.recovery_packages "
                    "WHERE recovery_key ~ '^R[0-9]+:' "
                    "ORDER BY split_part(split_part(recovery_key,':',1),'R',2)::int "
                    "DESC, created_at DESC LIMIT 1")
                row = cur.fetchone()
        if not row:
            return None
        return {
            "ref": "life:recovery:" + row[0],
            "version": row[0].split(":", 1)[0],
            "digest": str(row[1]).strip(),
            "status": row[2],
            "verified": False,  # Manifest and ZIP must be read separately
        }


def build_live_entry_ports(*, connect, grant: WorkspaceGrant):
    """Construct ports only after trusted host authentication."""
    if not grant.actor_id or not grant.adapter_id or not grant.allowed_workspaces:
        raise PermissionError("Trusted scope is required")
    store = PostgresWorkspaceContinuity(connect)
    return (
        BoundActivityHistory(store=store, grant=grant),
        PostgresRecoveryReference(connect=connect,grant=grant),
    )
    

def build_full_entry_ports(*, connect, grant: WorkspaceGrant):
    """Trusted 3-port bundle, retaining the historical 2-port interface."""
    history, recovery = build_live_entry_ports(connect=connect, grant=grant)
    return (history, recovery,
            BoundHandoffIndex(store=history.store,grant=grant))
    )
