"""Live LIFE PostgreSQL Registry port (read-only; authorization is gateway-owned).

No project, branch or Start-Full is created by reads. Missing branch/state
returns UNKNOWN: a project-level label alone is not a verified checkpoint.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .contracts import ProjectProfile, ProjectState, ProjectStatus
from .continuity_runtime import Source
from .continuity_service import TrustedAccess


class SourceProvider(Protocol):
    def list_sources(self, project_id: str, access: TrustedAccess) -> tuple[Source, ...]: ...
    def read_source(self, ref: str, revision: str, access: TrustedAccess) -> bytes: ...


@dataclass(frozen=True)
class NoSources:
    def list_sources(self, project_id: str, access: TrustedAccess) -> tuple[Source, ...]:
        return ()

    def read_source(self, ref: str, revision: str, access: TrustedAccess) -> bytes:
        raise PermissionError("No canonical source provider configured")


class PostgresCanonicalRepository:
    """Read project key/branch/state from LIFE project tables using bound SQL.

    `authorized_projects` must be injected from trusted auth and contain a
    project key or UUID. Never derive it from the model or request payload.
    """
    def __init__(self, connect, source_provider: SourceProvider | None = None,
                 *, branch_key: str = "main",
                 trusted_source_grants: dict[str, tuple[str, ...]] | None = None) -> None:
        self._connect = connect
        self._provider = source_provider or NoSources()
        # Only a protected operator-configured mapping may grant document reads.
        self._trusted_source_grants = trusted_source_grants or {}
        if not branch_key.strip():
            raise ValueError("branch_key cannot be empty")
        self._branch_key = branch_key

    def resolve_project(self, project_id: str | None,
                        access: TrustedAccess) -> tuple[ProjectProfile, ProjectState] | None:
        if project_id is None:
            # Automatic discovery is safe only for one independently granted project.
            if len(access.authorized_projects) != 1:
                return None
            project_id = next(iter(access.authorized_projects))
        if project_id not in access.authorized_projects:
            return None
        with self._connect() as connection:
            with connection.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT p.project_id::text, p.project_key, p.domain, "
                    "p.scope_manifest_ref, p.current_policy_version, "
                    "s.state, s.revision, s.last_checkpoint_id::text "
                    "FROM life.projects p "
                    "LEFT JOIN life.project_branches b "
                    "ON b.project_id=p.project_id AND b.branch_key=%s "
                    "LEFT JOIN life.project_states s "
                    "ON s.project_id=p.project_id AND s.branch_id=b.branch_id "
                    "WHERE (p.project_key=%s OR p.project_id::text=%s) LIMIT 1",
                    (self._branch_key, project_id, project_id),
                )
                row = cur.fetchone()
        if row is None:
            return None
        (db_id, key, domain, scope_ref, policy_version, raw_state,
         revision, checkpoint) = row
        if key not in access.authorized_projects and db_id not in access.authorized_projects:
            return None
        status = ProjectStatus(raw_state) if raw_state in ProjectStatus._value2member_map_ else ProjectStatus.UNKNOWN
        profile = ProjectProfile(
            project_id=key, domain=domain, scope_manifest_ref=scope_ref,
            policy_version=policy_version,
            allowed_source_refs=tuple(self._trusted_source_grants.get(key, ())),
        )
        state = ProjectState(
            project_id=key, state=status, revision=revision or 0,
            latest_checkpoint_ref=checkpoint,
        )
        return profile, state

    def list_sources(self, project_id: str,
                     access: TrustedAccess) -> tuple[Source, ...]:
        if project_id not in access.authorized_projects:
            return ()
        return self._provider.list_sources(project_id, access)

    def read_source(self, ref: str, revision: str, access: TrustedAccess) -> bytes:
        return self._provider.read_source(ref, revision, access)
