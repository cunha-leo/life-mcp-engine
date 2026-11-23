"""Provider-neutral LIFE artifact catalog with stable Drive IDs.

A local SQLite implementation enables deterministic integration testing and
offline portability. This is not the production PostgreSQL catalog: the
production writer must enforce project/actor grants server-side.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import sqlite3
from typing import Protocol


@dataclass(frozen=True)
class ArtifactRecord:
    artifact_id: str
    workspace_id: str
    drive_file_id: str
    parent_drive_id: str
    kind: str
    title: str
    sha256: str
    revision: str
    session_id: str
    adapter_id: str
    module: str = ""
    lesson: str = ""
    subject: str = ""
    tags: tuple[str, ...] = ()
    source_refs: tuple[str, ...] = ()

    def __post_init__(self):
        for k in ("artifact_id", "workspace_id", "drive_file_id",
                  "parent_drive_id", "kind", "title", "sha256",
                  "revision", "session_id", "adapter_id"):
            if not getattr(self, k):
                raise ValueError(f"Missing artifact field: {k}")
        if len(self.sha256) != 64 or any(c not in "0123456789abcdef" for c in self.sha256):
            raise ValueError("Invalid artifact digest")


class ArtifactCatalog(Protocol):
    def register(self, item: ArtifactRecord, *, authorized_workspaces: frozenset[str]) -> None: ...
    def search(self, *, authorized_workspaces: frozenset[str], workspace_id: str,
               query: str = "", kind: str | None = None, lesson: str | None = None,
               limit: int = 20) -> list[ArtifactRecord]: ...


class SqliteArtifactCatalog:
    """Durable local/test catalog. Do not place live DB in a synced Drive folder."""

    def __init__(self, database: str):
        self.database = database
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS artifact_catalog (
                artifact_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL,
                drive_file_id TEXT NOT NULL UNIQUE, parent_drive_id TEXT NOT NULL,
                kind TEXT NOT NULL, title TEXT NOT NULL, sha256 TEXT NOT NULL,
                revision TEXT NOT NULL, session_id TEXT NOT NULL, adapter_id TEXT NOT NULL,
                module TEXT NOT NULL, lesson TEXT NOT NULL, subject TEXT NOT NULL,
                tags TEXT NOT NULL, source_refs TEXT NOT NULL)""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_artifact_workspace ON artifact_catalog(workspace_id, kind, lesson)")

    def _connect(self):
        return sqlite3.connect(self.database)

    def register(self, item: ArtifactRecord, *, authorized_workspaces: frozenset[str]) -> None:
        if item.workspace_id not in authorized_workspaces:
            raise PermissionError("Workspace not authorized")
        with self._connect() as db:
            old = db.execute("SELECT artifact_id, sha256, revision FROM artifact_catalog WHERE drive_file_id=?",
                             (item.drive_file_id,)).fetchone()
            if old is not None:
                if old != (item.artifact_id, item.sha256, item.revision):
                    raise ValueError("Artifact revision changed: explicit reconciliation required")
                return
            db.execute("INSERT INTO artifact_catalog VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (item.artifact_id, item.workspace_id, item.drive_file_id,
                 item.parent_drive_id, item.kind, item.title, item.sha256,
                 item.revision, item.session_id, item.adapter_id, item.module,
                 item.lesson, item.subject, json.dumps(item.tags, ensure_ascii=False),
                 json.dumps(item.source_refs, ensure_ascii=False)))

    def search(self, *, authorized_workspaces: frozenset[str], workspace_id: str,
               query: str = "", kind: str | None = None, lesson: str | None = None,
               limit: int = 20) -> list[ArtifactRecord]:
        if workspace_id not in authorized_workspaces:
            raise PermissionError("Workspace not authorized")
        if not 1 <= limit <= 100:
            raise ValueError("Invalid limit")
        sql = "SELECT * FROM artifact_catalog WHERE workspace_id=?"
        params: list = [workspace_id]
        if kind:
            sql += " AND kind=?"
            params.append(kind)
        if lesson:
            sql += " AND lesson=?"
            params.append(lesson)
        if query.strip():
            sql += " AND (lower(title) LIKE ? ESCAPE '!' OR lower(subject) LIKE ? ESCAPE '!' OR lower(tags) LIKE ? ESCAPE '!')"
            value = "%" + query.strip().lower().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
            params.extend((value, value, value))
        sql += " ORDER BY rowid DESC LIMIT ?"
        params.append(limit)
        with self._connect() as db:
            rows = db.execute(sql, params).fetchall()
        return [
            ArtifactRecord(*r[:13],
                           tags=tuple(json.loads(r[13])),
                           source_refs=tuple(json.loads(r[14])))
            for r in rows
        ]


class BinaryArtifactSource(Protocol):
    def read_file(self, drive_file_id: str) -> bytes: ...


def retrieve_artifact(*, catalog: ArtifactCatalog, source: BinaryArtifactSource,
                      authorized_workspaces: frozenset[str], workspace_id: str,
                      query: str, kind: str | None = None, lesson: str | None = None,
                      limit: int = 10) -> list[tuple[ArtifactRecord, bytes]]:
    """Retrieve exact bytes; do not emit previews until digest is verified."""
    matches = catalog.search(authorized_workspaces=authorized_workspaces,
                             workspace_id=workspace_id, query=query, kind=kind,
                             lesson=lesson, limit=limit)
    result = []
    for item in matches:
        payload = source.read_file(item.drive_file_id)
        if sha256(payload).hexdigest() != item.sha256:
            raise ValueError(f"Artifact content mismatch: {item.artifact_id}")
        result.append((item, payload))
    return result


