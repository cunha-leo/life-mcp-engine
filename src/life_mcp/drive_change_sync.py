"""LIFE Drive Sync — read-only mirror of Drive metadata and change history.

Uses Drive v3 IDs, not paths. Missing/removed resources are never deleted from
the LIFE database: they become unavailable pending reconciliation. A move
changes parent_id, preserving identity and history. New files can be discovered
without pre-written manifests; content hashes require a separate verification
step before publication into the searchable artifact catalog.

The SQLite store is for local validation/portable adapters. Production must
use equivalent PostgreSQL tables and trusted OAuth; no token is stored here.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import json
import sqlite3
from typing import Protocol


FOLDER = "application/vnd.google-apps.folder"


class DriveMetadataPort(Protocol):
    def list_children(self, folder_id: str) -> list[dict]: ...
    def list_changes(self, token: str) -> dict: ...
    def start_token(self) -> str: ...


@dataclass(frozen=True)
class DriveRoot:
    workspace_key: str
    folder_id: str


class SqliteDriveMirror:
    def __init__(self, path: str, roots: tuple[DriveRoot, ...]) -> None:
        if not roots or len({r.folder_id for r in roots}) != len(roots):
            raise ValueError("Unique configured roots required")
        self.path = path
        self.roots = {r.folder_id: r.workspace_key for r in roots}
        with self._db() as conn:
            conn.executescript("""CREATE TABLE IF NOT EXISTS drive_nodes (
                file_id text PRIMARY KEY,
                parent_id text,
                name text NOT NULL,
                mime_type text NOT NULL,
                version text,
                modified_time text,
                trashed integer NOT NULL DEFAULT 0,
                availability text NOT NULL,
                workspace_key text,
                lifecycle_hint text NOT NULL DEFAULT 'NORMAL',
                metadata text NOT NULL
            );
            CREATE TABLE IF NOT EXISTS drive_sync_events (
                sequence integer PRIMARY KEY AUTOINCREMENT,
                file_id text NOT NULL,
                event_kind text NOT NULL,
                before_json text,
                after_json text
            );
            CREATE TABLE IF NOT EXISTS drive_sync_state (
                scope text PRIMARY KEY,
                page_token text NOT NULL,
                initialized integer NOT NULL DEFAULT 0
            );""")
            for root, scope in self.roots.items():
                conn.execute("INSERT OR IGNORE INTO drive_nodes "
                             "(file_id,name,mime_type,availability,workspace_key,metadata) "
                             "VALUES (?,?,?,'ACTIVE',?,?)",
                             (root,scope,FOLDER,scope,json.dumps({"id":root,"name":scope,"mimeType":FOLDER})))

    def _db(self):
        return sqlite3.connect(self.path)

    def cursor(self) -> str | None:
        with self._db() as conn:
            row=conn.execute("SELECT page_token FROM drive_sync_state WHERE scope='drive' AND initialized=1").fetchone()
        return row[0] if row else None

    @staticmethod
    def _prepare(item: dict) -> tuple:
        file_id=item.get("id")
        if not file_id or not item.get("name") or not item.get("mimeType"):
            raise ValueError("Incomplete Drive metadata; no cursor advanced")
        parents=item.get("parents") or []
        if len(parents)>1:
            raise ValueError("Ambiguous Drive parents")
        return (file_id, parents[0] if parents else None, item["name"],item["mimeType"],
                str(item.get("version") or ""),item.get("modifiedTime") or "",
                int(bool(item.get("trashed",False))), json.dumps(item,ensure_ascii=False,sort_keys=True))

    def _upsert(self, conn, item: dict, removed: bool = False) -> None:
        file_id=item.get("id")
        if not file_id:
            raise ValueError("Drive event without fileId")
        row=conn.execute("SELECT parent_id,name,mime_type,version,modified_time,trashed,availability,workspace_key,metadata "
                         "FROM drive_nodes WHERE file_id=?",(file_id,)).fetchone()
        before=json.dumps(row,ensure_ascii=False) if row else None
        if removed:
            # 'removed' can also mean permission revoked, not necessarily deletion.
            if row:
                conn.execute("UPDATE drive_nodes SET availability='UNAVAILABLE' WHERE file_id=?",(file_id,))
            else:
                # Keep identity, but avoid publishing unverified metadata.
                conn.execute("INSERT INTO drive_nodes(file_id,name,mime_type,availability,metadata) "
                             "VALUES (?,?,?,'UNAVAILABLE',?)",(file_id,'[unavailable]','application/octet-stream','{}'))
            kind="REMOVED_OR_ACCESS_LOST"
        else:
            prepared=self._prepare(item)
            conn.execute("INSERT INTO drive_nodes(file_id,parent_id,name,mime_type,version,modified_time,trashed,availability,metadata) "
                         "VALUES (?,?,?,?,?,?,?,'PENDING_RECONCILIATION',?) "
                         "ON CONFLICT(file_id) DO UPDATE SET "
                         "parent_id=excluded.parent_id,name=excluded.name,mime_type=excluded.mime_type,"
                         "version=excluded.version,modified_time=excluded.modified_time,"
                         "trashed=excluded.trashed,availability='PENDING_RECONCILIATION',metadata=excluded.metadata",
                         prepared)
            kind="DISCOVERED" if not row else ("MODIFIED_OR_MOVED" if row[:6] != prepared[1:7] else "METADATA_REFRESHED")
        conn.execute("INSERT INTO drive_sync_events(file_id,event_kind,before_json,after_json) VALUES(?,?,?,?)",
                     (file_id,kind,before,json.dumps(item,ensure_ascii=False,sort_keys=True)))

    def _rescope(self, conn) -> None:
        rows=conn.execute("SELECT file_id,parent_id,trashed,availability,name FROM drive_nodes").fetchall()
        by_id={r[0]:r for r in rows}
        cache={}
        def scope_for(file_id: str, seen: frozenset[str] = frozenset()) -> tuple[str|None,str]:
            if file_id in cache:
                return cache[file_id]
            if file_id in seen:
                raise ValueError("Cyclic Drive parent graph")
            row=by_id.get(file_id)
            if row is None:
                return None,"PENDING_RECONCILIATION"
            _,parent,trashed,availability,_name=row
            if availability=="UNAVAILABLE":
                return None,"UNAVAILABLE"
            if trashed:
                return None,"TRASHED"
            if file_id in self.roots:
                return self.roots[file_id],"ACTIVE"
            if not parent:
                return None,"PENDING_RECONCILIATION"
            pscope,pstatus=scope_for(parent,seen|{file_id})
            if pstatus!="ACTIVE":
                return None,pstatus
            return pscope,"ACTIVE"
        archive_labels={"old","99-archive","abstracted","previous","archive"}
        def archive_hint(file_id: str) -> str:
            checked=set()
            current=file_id
            while current and current in by_id:
                if current in checked:
                    raise ValueError("Cyclic Drive archive ancestry")
                checked.add(current)
                row=by_id[current]
                if row[4].strip().casefold() in archive_labels:
                    return "ARCHIVE_PATH"
                current=row[1]
            return "NORMAL"
        for file_id in by_id:
            workspace,status=scope_for(file_id)
            cache[file_id]=(workspace,status)
            hint=archive_hint(file_id)
            conn.execute("UPDATE drive_nodes SET workspace_key=?,availability=?,lifecycle_hint=? WHERE file_id=?",
                         (workspace,status,hint,file_id))

    def initialize(self, drive: DriveMetadataPort) -> dict:
        if self.cursor() is not None:
            raise RuntimeError("Already initialized, use poll")
        # Token first: changes during BFS will be replayed after baseline.
        token=drive.start_token()
        if not token:
            raise ValueError("No Drive changes token")
        queued=deque(self.roots)
        seen=set()
        # Query all pages of every authorized folder via DriveMetadataPort.
        staged=[]
        while queued:
            folder=queued.popleft()
            if folder in seen:
                continue
            seen.add(folder)
            for item in drive.list_children(folder):
                if not isinstance(item,dict):
                    raise ValueError("Invalid Drive listing")
                if not item.get("parents") or folder not in item["parents"]:
                    raise ValueError("Unexpected parent in Drive listing")
                self._prepare(item)
                staged.append(item)
                if item["mimeType"]==FOLDER and not item.get("trashed"):
                    queued.append(item["id"])
        with self._db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for item in staged:
                self._upsert(conn,item)
            self._rescope(conn)
            conn.execute("INSERT INTO drive_sync_state(scope,page_token,initialized) VALUES('drive',?,1)",(token,))
        return {"folders_scanned":len(seen),"items_found":len(staged),"cursor_saved":True}

    def poll(self, drive: DriveMetadataPort, *, max_pages: int = 100) -> dict:
        token=self.cursor()
        if token is None:
            raise RuntimeError("Full baseline required before polling")
        pages=0
        seen_tokens=set()
        processed=0
        while pages < max_pages:
            if token in seen_tokens:
                raise ValueError("Drive API repeated page token")
            seen_tokens.add(token)
            result=drive.list_changes(token)
            if not isinstance(result,dict) or not isinstance(result.get("changes"),list):
                raise ValueError("Invalid Drive change response")
            next_token=result.get("nextPageToken") or result.get("newStartPageToken")
            if not next_token:
                raise ValueError("No next/change start token: preserve prior cursor")
            # A newly discovered folder can already contain files added before
            # its parent change arrived. Expand its subtree before cursor commit.
            # An API error mid-walk must not advance the token.
            additions=[]
            # A Drive change stream is account-wide; never persist metadata of
            # files outside the roots. Consider previously known descendants
            # too, so moves out / access removal remain observable.
            with self._db() as conn:
                known={row[0] for row in conn.execute("SELECT file_id FROM drive_nodes")}
            candidates=[]
            incoming={event.get("fileId"): event.get("file") for event in result["changes"]
                      if event.get("file") and not event.get("removed")}
            accepted_ids=set(known)
            # Descendants may precede newly created parents within one page.
            for _ in range(len(incoming)+1):
                before=len(accepted_ids)
                for file_id,payload in incoming.items():
                    if file_id in accepted_ids:
                        continue
                    if any(p in accepted_ids for p in (payload.get("parents") or [])):
                        accepted_ids.add(file_id)
                if len(accepted_ids)==before:
                    break
            candidates=[event for event in result["changes"]
                        if event.get("fileId") in accepted_ids]
            # In-scope newly discovered folders can already contain files.
            new_folders=[event["fileId"] for event in candidates
                         if event.get("file") and event["file"].get("mimeType")==FOLDER
                         and not event["file"].get("trashed")
                         and event["fileId"] not in known]
            pending=deque(new_folders)
            walked=set()
            while pending:
                folder_id=pending.popleft()
                if folder_id in walked:
                    continue
                walked.add(folder_id)
                for child in drive.list_children(folder_id):
                    if folder_id not in (child.get("parents") or []):
                        raise ValueError("Unexpected child parent in new folder")
                    self._prepare(child)
                    additions.append(child)
                    if child["mimeType"]==FOLDER and not child.get("trashed"):
                        pending.append(child["id"])
            # Full page and cursor commit atomically; any failure rolls it back.
            with self._db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                for item in candidates:
                    if not item.get("fileId"):
                        raise ValueError("Missing Drive change fileId")
                    if item.get("removed") or not item.get("file"):
                        self._upsert(conn,{"id":item["fileId"]},removed=True)
                    else:
                        payload=dict(item["file"])
                        if payload.get("id")!=item["fileId"]:
                            raise ValueError("Mismatched change identity")
                        self._upsert(conn,payload)
                    processed+=1
                for child in additions:
                    self._upsert(conn,child)
                    processed+=1
                self._rescope(conn)
                conn.execute("UPDATE drive_sync_state SET page_token=? WHERE scope='drive'",(next_token,))
            pages+=1
            token=next_token
            if not result.get("nextPageToken"):
                break
        return {"pages":pages,"events_processed":processed,"has_more":bool(result.get("nextPageToken")),"cursor_saved":True}

    def snapshot(self) -> list[dict]:
        with self._db() as conn:
            rows=conn.execute("SELECT file_id,parent_id,name,mime_type,version,availability,workspace_key,lifecycle_hint "
                              "FROM drive_nodes ORDER BY file_id").fetchall()
        keys=("file_id","parent_id","name","mime_type","version","availability","workspace_key","lifecycle_hint")
        return [dict(zip(keys,row)) for row in rows]

    def events(self) -> list[tuple]:
        with self._db() as conn:
            return conn.execute("SELECT file_id,event_kind FROM drive_sync_events ORDER BY sequence").fetchall()
