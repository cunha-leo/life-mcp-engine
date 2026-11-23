"""M2.1 PostgreSQL persistence boundary (internal API; not an exposed MCP tool).

No user-controlled SQL identifiers; every value is bound through psycopg.
The calling service MUST authorize the activity before using this repository.
The role life_mcp_app has INSERT-only privileges on the append-only ledger.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4


class PersistenceUnavailable(RuntimeError):
    """Missing credentials, database unavailable or incorrect schema."""


@dataclass(frozen=True)
class DatabaseStatus:
    database: str
    current_user: str
    migration: str
    project_count: int


class LifeStore:
    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn

    def _connection_string(self) -> str:
        if self._dsn is not None:
            return self._dsn
        secret_file = os.getenv("LIFE_DATABASE_URL_FILE", "")
        if secret_file:
            try:
                with open(secret_file, encoding="utf-8") as handle:
                    return handle.read().strip()
            except OSError as exc:
                raise PersistenceUnavailable("Database secret file unavailable") from exc
        return os.getenv("LIFE_DATABASE_URL", "")

    def _connect(self):
        dsn = self._connection_string()
        if not dsn:
            raise PersistenceUnavailable("LIFE_DATABASE_URL or LIFE_DATABASE_URL_FILE is not configured")
        try:
            import psycopg
        except ImportError as exc:
            raise PersistenceUnavailable("Install the postgres optional dependency") from exc
        return psycopg.connect(dsn, connect_timeout=5, options="-c search_path=life,public")

    def status(self) -> DatabaseStatus:
        """Read-only internal diagnostic. Never return the connection string."""
        with self._connect() as connection:
            with connection.cursor() as cur:
                cur.execute(
                    "SELECT current_database(), current_user, "
                    "(SELECT version FROM life.schema_migrations ORDER BY applied_at DESC LIMIT 1), "
                    "(SELECT count(*) FROM life.projects)"
                )
                db, role, migration, count = cur.fetchone()
                if not migration:
                    raise PersistenceUnavailable("No LIFE migration registered")
                return DatabaseStatus(db, role, migration, count)

    def recent_events(self, project_id: UUID, limit: int = 20) -> list[dict]:
        """Internal filtered query; the caller must have been authorized for project_id."""
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self._connect() as connection:
            with connection.cursor() as cur:
                cur.execute(
                    "SELECT e.event_id, e.event_type, e.occurred_at, e.evidence_status "
                    "FROM life.activity_events e "
                    "JOIN life.operations o ON o.operation_id = e.operation_id "
                    "WHERE o.project_id = %s "
                    "ORDER BY e.occurred_at DESC LIMIT %s",
                    (project_id, limit),
                )
                return [dict(zip(("event_id", "event_type", "occurred_at", "evidence_status"), row))
                        for row in cur.fetchall()]

    def record_activity(
        self,
        *,
        project_id: UUID,
        operation_kind: str,
        event_type: str,
        request_key: str,
        idempotency_key: str,
        actor_id: UUID | None = None,
        policy_version: str | None = None,
        correlation_id: UUID | None = None,
        payload: dict | None = None,
    ) -> UUID:
        """Atomic internal event recording, idempotent on both request and event keys.

        This intentionally does NOT authorize itself and MUST NOT be directly
        exposed to unauthenticated MCP users. The caller supplies a verified
        project/actor context after explicit Permission Guard approval.
        """
        if not operation_kind.strip() or not event_type.strip():
            raise ValueError("operation_kind and event_type are mandatory")
        if not request_key.strip() or not idempotency_key.strip():
            raise ValueError("idempotency keys are mandatory")
        if not actor_id or not policy_version:
            raise ValueError("Verified actor and policy version are mandatory")
        from psycopg.types.json import Jsonb
        corr = correlation_id or uuid4()
        with self._connect() as connection:
            with connection.transaction():
                with connection.cursor() as cur:
                    cur.execute(
                        "SELECT current_policy_version FROM life.projects WHERE project_id=%s",
                        (project_id,),
                    )
                    project = cur.fetchone()
                    if project is None or project[0] != policy_version:
                        raise ValueError("Unknown project or stale policy version")
                    cur.execute("SELECT 1 FROM life.actors WHERE actor_id=%s", (actor_id,))
                    if cur.fetchone() is None:
                        raise ValueError("Unknown actor")
                    cur.execute(
                        "INSERT INTO life.operations"
                        " (correlation_id, project_id, initiator_actor_id, "
                        " operation_kind, status, request_key, policy_version)"
                        " VALUES (%s,%s,%s,%s,'RECORDED',%s,%s)"
                        " ON CONFLICT (request_key) DO NOTHING"
                        " RETURNING operation_id, correlation_id",
                        (corr, project_id, actor_id, operation_kind, request_key, policy_version),
                    )
                    op = cur.fetchone()
                    if op is None:
                        cur.execute(
                            "SELECT operation_id, correlation_id, project_id, operation_kind, "
                            "initiator_actor_id, policy_version "
                            "FROM life.operations WHERE request_key=%s", (request_key,)
                        )
                        existing = cur.fetchone()
                        if (existing is None or existing[2] != project_id
                                or existing[3] != operation_kind
                                or existing[4] != actor_id or existing[5] != policy_version):
                            raise ValueError("request_key collision with a different operation")
                        op_id, corr = existing[:2]
                    else:
                        op_id, corr = op
                    cur.execute(
                        "INSERT INTO life.activity_events"
                        " (operation_id, correlation_id, event_type, idempotency_key,"
                        " actor_id, occurred_at, payload, evidence_status)"
                        " VALUES (%s,%s,%s,%s,%s,%s,%s,'UNVERIFIED')"
                        " ON CONFLICT (idempotency_key) DO NOTHING RETURNING event_id",
                        (op_id, corr, event_type, idempotency_key,
                         actor_id, datetime.now(timezone.utc), Jsonb(payload or {})),
                    )
                    if cur.fetchone() is None:
                        cur.execute(
                            "SELECT operation_id, event_type, actor_id, payload "
                            "FROM life.activity_events WHERE idempotency_key=%s",
                            (idempotency_key,)
                        )
                        ev = cur.fetchone()
                        if (ev is None or ev[0] != op_id or ev[1] != event_type
                                or ev[2] != actor_id or ev[3] != (payload or {})):
                            raise ValueError("event idempotency_key collision")
            return op_id
