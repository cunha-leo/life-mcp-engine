"""LIFE per-workspace session event journal and consistency-aware steward.

These are embedded/adapter-side ports; caller identity and write permissions
must be independently authenticated by the hosting service. The journal has
no ability to read private chat history by itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3
from typing import Protocol


@dataclass(frozen=True)
class SessionEvent:
    event_id: str
    workspace_id: str
    session_id: str
    adapter_id: str
    category: str  # lesson, note, decision, hypothesis, question, artifact, checkpoint
    payload: dict
    occurred_at: str
    evidence_refs: tuple[str, ...] = ()


class SqliteSessionJournal:
    def __init__(self, database: str):
        self.database=database
        with sqlite3.connect(database) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS session_event (
                event_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL,
                session_id TEXT NOT NULL, adapter_id TEXT NOT NULL,
                category TEXT NOT NULL,payload TEXT NOT NULL,
                occurred_at TEXT NOT NULL,evidence_refs TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_session_workspace ON session_event(workspace_id, occurred_at DESC)")

    def append(self, item: SessionEvent, *, authorized_workspaces: frozenset[str]) -> None:
        if item.workspace_id not in authorized_workspaces:
            raise PermissionError("Workspace not authorized")
        if not all((item.event_id,item.session_id,item.adapter_id,item.category,item.occurred_at)):
            raise ValueError("Incomplete event")
        if item.category not in {"lesson","note","decision","hypothesis","question","artifact","checkpoint","handoff"}:
            raise ValueError("Unknown event category")
        body=json.dumps(item.payload,sort_keys=True,ensure_ascii=False)
        refs=json.dumps(item.evidence_refs,ensure_ascii=False)
        with sqlite3.connect(self.database) as db:
            old=db.execute("SELECT workspace_id,session_id,adapter_id,category,payload,occurred_at,evidence_refs FROM session_event WHERE event_id=?",(item.event_id,)).fetchone()
            values=(item.workspace_id,item.session_id,item.adapter_id,item.category,body,item.occurred_at,refs)
            if old is not None:
                if old!=values:
                    raise ValueError("Event idempotency collision")
                return
            db.execute("INSERT INTO session_event VALUES (?,?,?,?,?,?,?,?)",(item.event_id,*values))

    def recent(self, *, authorized_workspaces: frozenset[str],
               workspace_id: str, limit: int = 20) -> list[SessionEvent]:
        if workspace_id not in authorized_workspaces:
            raise PermissionError("Workspace not authorized")
        if not 1 <= limit <= 100:
            raise ValueError("Invalid history limit")
        with sqlite3.connect(self.database) as db:
            rows=db.execute("SELECT * FROM session_event WHERE workspace_id=? ORDER BY occurred_at DESC,event_id DESC LIMIT ?",(workspace_id,limit)).fetchall()
        return [SessionEvent(r[0],r[1],r[2],r[3],r[4],json.loads(r[5]),r[6],tuple(json.loads(r[7]))) for r in rows]


@dataclass(frozen=True)
class StewardUpdate:
    workspace_id: str
    drive_file_id: str
    expected_revision: str
    contents: bytes
    reason: str
    idempotency_key: str


class VersionedDocumentPort(Protocol):
    def revision(self, file_id: str) -> str: ...
    def write_if_revision(self, *, file_id: str, expected_revision: str,
                          contents: bytes, idempotency_key: str) -> str: ...
    def read_file(self, file_id: str) -> bytes: ...


def apply_steward_update(*, update: StewardUpdate, documents: VersionedDocumentPort,
                         authorized_workspaces: frozenset[str],
                         authorized_document_ids: frozenset[str],
                         standing_write_policy: bool) -> dict:
    """CAS + readback; no write if approval, scope or revision absent."""
    if not standing_write_policy:
        raise PermissionError("Steward write policy not approved")
    if update.workspace_id not in authorized_workspaces or update.drive_file_id not in authorized_document_ids:
        raise PermissionError("Document outside approved scope")
    if not update.contents or not update.idempotency_key or not update.reason:
        raise ValueError("Incomplete steward write")
    current=documents.revision(update.drive_file_id)
    if current!=update.expected_revision:
        return {"status":"CONFLICT","drive_file_id":update.drive_file_id,
                "expected_revision":update.expected_revision,"current_revision":current}
    new_revision=documents.write_if_revision(
        file_id=update.drive_file_id,expected_revision=update.expected_revision,
        contents=update.contents,idempotency_key=update.idempotency_key)
    expected_hash=sha256(update.contents).hexdigest()
    if sha256(documents.read_file(update.drive_file_id)).hexdigest()!=expected_hash:
        return {"status":"READBACK_FAILED","drive_file_id":update.drive_file_id}
    return {"status":"VERIFIED","drive_file_id":update.drive_file_id,
            "revision":new_revision,"sha256":expected_hash}
