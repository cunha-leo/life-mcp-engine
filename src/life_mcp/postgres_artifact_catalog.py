"""PostgreSQL artifact catalog port for LIFE M2.9 migration DRAFT.

Internal-only adapter: the host must authenticate the actor and authorize
workspace IDs server-side. A dedicated scoped writer role must be provisioned;
this module does not grant or assume privileges and is not an MCP endpoint.
"""
from __future__ import annotations
import json

from .artifact_catalog import ArtifactRecord


class PostgresArtifactCatalog:
    def __init__(self, connect):
        self._connect = connect

    def register(self, item: ArtifactRecord, *, authorized_workspaces: frozenset[str]) -> None:
        if item.workspace_id not in authorized_workspaces:
            raise PermissionError('Workspace not authorized')
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT artifact_id,drive_file_id,sha256,revision_ref FROM life.workspace_artifact_index "
                    "WHERE drive_file_id=%s FOR UPDATE", (item.drive_file_id,))
                existing=cur.fetchone()
                if existing:
                    if tuple(existing)!=(item.artifact_id,item.drive_file_id,item.sha256,item.revision):
                        raise ValueError('Artifact revision conflict requires reconciliation')
                    return
                cur.execute(
                    "INSERT INTO life.workspace_artifact_index "
                    "(artifact_id,workspace_key,drive_file_id,drive_parent_id,revision_ref,sha256, "
                    "artifact_kind,title,subject,module_ref,lesson_ref,tags,source_refs,adapter_id,source_session_ref) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s)",
                    (item.artifact_id,item.workspace_id,item.drive_file_id,item.parent_drive_id,
                     item.revision,item.sha256,item.kind,item.title,item.subject,item.module,
                     item.lesson,json.dumps(item.tags),json.dumps(item.source_refs),
                     item.adapter_id,item.session_id))

    def search(self, *, authorized_workspaces: frozenset[str], workspace_id: str,
               query: str = '', kind: str | None = None, lesson: str | None = None,
               limit: int = 20) -> list[ArtifactRecord]:
        if workspace_id not in authorized_workspaces:
            raise PermissionError('Workspace not authorized')
        if not 1 <= limit <= 100:
            raise ValueError('Invalid limit')
        sql=("SELECT artifact_id,workspace_key,drive_file_id,drive_parent_id,"
             "artifact_kind,title,sha256,revision_ref,adapter_id,"
             "module_ref,lesson_ref,subject,tags,source_refs,source_session_ref "
             "FROM life.workspace_artifact_index WHERE workspace_key=%s")
        params=[workspace_id]
        if kind:
            sql+=" AND artifact_kind=%s"
            params.append(kind)
        if lesson:
            sql+=" AND lesson_ref=%s"
            params.append(lesson)
        if query.strip():
            sql+=" AND (title ILIKE %s OR subject ILIKE %s OR tags::text ILIKE %s)"
            like="%"+query.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+"%"
            params.extend([like]*3)
        sql+=" ORDER BY created_at DESC, artifact_id LIMIT %s"
        params.append(limit)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(sql,tuple(params))
                rows=cur.fetchall()
        # Source session needs dedicated join before full provenance is available.
        return [
            ArtifactRecord(artifact_id=r[0], workspace_id=r[1], drive_file_id=r[2],
                           parent_drive_id=r[3], kind=r[4], title=r[5], sha256=r[6],
                           revision=r[7], session_id=r[14],
                           adapter_id=r[8], module=r[9] or '',lesson=r[10] or '',
                           subject=r[11] or '',tags=tuple(r[12] or ()),
                           source_refs=tuple(r[13] or ()))
            for r in rows
        ]


