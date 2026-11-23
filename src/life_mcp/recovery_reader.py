"""Internal-only project scoped Recovery reader. NOT an MCP tool.

A trusted backend adapter must establish caller identity and project membership
outside of this module. The database role must have narrowly scoped read grants.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID
from typing import Protocol

from .policy import AccessDenied


@dataclass(frozen=True, slots=True)
class VerifiedReadContext:
    """Attestation minted by a trusted server adapter, never client request JSON."""
    actor_id: UUID
    project_id: UUID
    session_id: str
    identity_provider: str
    identity_verified: bool
    project_authorized: bool
    policy_version: str
    source_ids: frozenset[UUID]

    def __post_init__(self) -> None:
        if not self.session_id.strip() or not self.identity_provider.strip():
            raise ValueError("Session and verified identity provider required")
        if not self.policy_version.strip():
            raise ValueError("Policy version required")


@dataclass(frozen=True, slots=True)
class SegmentHit:
    segment_id: str
    artifact_revision_id: str
    source_id: str
    archive_version: str | None
    source_path: str | None
    heading: str
    category: str
    excerpt: str
    ordinal: int
    segment_sha256: str


class ReadConnection(Protocol):
    def cursor(self): ...
    def __enter__(self): ...
    def __exit__(self, exc_type, exc, tb): ...


class RecoveryReadStore:
    """Read-only queries with explicit project, source and immutable content refs."""

    def __init__(self, connect) -> None:
        self._connect = connect

    def search(self, *, project_id: UUID, source_ids: frozenset[UUID],
               term: str, limit: int) -> list[SegmentHit]:
        # A direct use of this repository is privileged internal code.
        # Source/project authorization must be performed by the gateway.
        if not source_ids:
            return []
        if not 2 <= len(term.strip()) <= 150:
            raise ValueError("Search term must contain 2..150 characters")
        if not 1 <= limit <= 50:
            raise ValueError("Limit must be between 1 and 50")
        # Use PostgreSQL full-text search (GIN index, 'simple' configuration).
        # plainto_tsquery treats the user input as data, never SQL syntax.
        statement = (
            "SELECT s.segment_id, r.artifact_revision_id, a.source_id, "
            "r.revision_ref, a.canonical_ref, s.heading, s.category, "
            "left(s.content,1200), s.ordinal, s.segment_sha256 "
            "FROM life.artifact_segments s "
            "JOIN life.artifact_revisions r ON r.artifact_revision_id=s.artifact_revision_id "
            "JOIN life.artifacts a ON a.artifact_id=r.artifact_id "
            "WHERE a.project_id=%s AND a.source_id=ANY(%s::uuid[]) "
            "AND to_tsvector('simple',s.content) @@ plainto_tsquery('simple',%s) "
            "ORDER BY s.created_at DESC,s.segment_id LIMIT %s"
        )
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(statement,(project_id,list(source_ids),term.strip(),limit))
                rows=cur.fetchall()
        return [SegmentHit(*[str(v) if i in (0,1,2,9) else v for i,v in enumerate(row)])
                for row in rows]

    def by_revision(self, *, project_id: UUID, source_ids: frozenset[UUID],
                    revision_id: UUID, limit: int) -> list[SegmentHit]:
        if not source_ids:
            return []
        if not 1 <= limit <= 50:
            raise ValueError("Limit must be between 1 and 50")
        statement=(
            "SELECT s.segment_id, r.artifact_revision_id, a.source_id, "
            "r.revision_ref, a.canonical_ref,s.heading,s.category, "
            "left(s.content,1200),s.ordinal,s.segment_sha256 "
            "FROM life.artifact_segments s "
            "JOIN life.artifact_revisions r ON r.artifact_revision_id=s.artifact_revision_id "
            "JOIN life.artifacts a ON a.artifact_id=r.artifact_id "
            "WHERE a.project_id=%s AND a.source_id=ANY(%s::uuid[]) "
            "AND r.artifact_revision_id=%s ORDER BY s.ordinal LIMIT %s"
        )
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(statement,(project_id,list(source_ids),revision_id,limit))
                rows=cur.fetchall()
        return [SegmentHit(*[str(v) if i in (0,1,2,9) else v for i,v in enumerate(row)])
                for row in rows]


class RecoveryReadGateway:
    """The gateway is only for trusted-server-created attestations."""

    def __init__(self, store: RecoveryReadStore, policy_versions: dict[UUID,str]) -> None:
        self.store=store
        self.policy_versions=policy_versions

    def _check(self, context: VerifiedReadContext) -> None:
        if not context.identity_verified or not context.project_authorized:
            raise AccessDenied("Unverified actor or project authorization")
        if context.project_id not in self.policy_versions:
            raise AccessDenied("Unknown project scope")
        if context.policy_version != self.policy_versions[context.project_id]:
            raise AccessDenied("Stale project authorization")
        if not context.source_ids:
            raise AccessDenied("No authorized sources")

    def search(self, *, context: VerifiedReadContext,
               term: str, limit: int=10) -> list[SegmentHit]:
        self._check(context)
        return self.store.search(project_id=context.project_id,
                                 source_ids=context.source_ids,term=term,limit=limit)

    def by_revision(self, *, context: VerifiedReadContext,
                    revision_id: UUID, limit: int=20) -> list[SegmentHit]:
        self._check(context)
        return self.store.by_revision(project_id=context.project_id,
                                      source_ids=context.source_ids,
                                      revision_id=revision_id,limit=limit)
