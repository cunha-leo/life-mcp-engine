"""Conservative sync of manifest-pinned Google Drive files to LIFE artifact index.

The source folder is an already-synced local Drive mount, not the Google Drive
API. The operator must independently verify Drive IDs and permissions before
adding a manifest entry. This process NEVER creates folders or changes files.

Two phase workflow: scan -> review dryrun -> emit SQL -> apply using dedicated
operator-controlled database migration route. Upsert conflicts are fatal.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json


@dataclass(frozen=True)
class IndexedFile:
    workspace_key: str
    parent_id: str
    file_id: str
    title: str
    kind: str
    digest: str
    size: int


def scan_manifest(manifest: Path, *, max_file_bytes: int = 25_000_000) -> tuple[IndexedFile, ...]:
    data = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if data.get("schema") != "life.drive.sync.manifest.v1":
        raise ValueError("Invalid manifest schema")
    result: list[IndexedFile] = []
    seen = set()
    for group in data["roots"]:
        root = Path(group["root"]).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Source root not directory")
        workspace = group["workspace_key"]
        parent_id = group["folder_id"]
        if not workspace or not parent_id:
            raise ValueError("Missing verified workspace/parent id")
        for title, file_id, kind in group["files"]:
            if not title or title in (".", "..") or Path(title).name != title:
                raise ValueError("Invalid filename or nested path")
            if not file_id or not kind or file_id in seen:
                raise ValueError("Duplicate or missing Drive file identity")
            seen.add(file_id)
            path = root / title
            if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
                raise ValueError("File absent or outside approved root")
            size = path.stat().st_size
            if not 0 < size <= max_file_bytes:
                raise ValueError("Source is empty or exceeds size bound")
            result.append(IndexedFile(workspace, parent_id, file_id, title,
                                      kind, sha256(path.read_bytes()).hexdigest(), size))
    return tuple(sorted(result, key=lambda x: (x.workspace_key,x.file_id)))


def sql_literal(v: str) -> str:
    if chr(0) in v:
        raise ValueError("NUL in string")
    return "'" + v.replace("'", "''") + "'"


def render_sql(items: tuple[IndexedFile, ...]) -> str:
    """Generate a reviewable migration. Abort if a Drive ID changed identity/hash."""
    if not items:
        raise ValueError("Empty manifest")
    values = []
    for f in items:
        vals = [
            "drive:" + f.file_id, f.workspace_key, f.file_id, f.parent_id,
            "local-sync:sha256:" + f.digest, f.digest, f.kind, f.title,
            f.title, "legacy:session-unknown", "drive-local-sync",
            "LOCAL_SYNC_HASH_VERIFIED",
        ]
        values.append("(" + ",".join(sql_literal(s) for s in vals) + ")")
    csv = ",\n".join(values)
    return f"""-- LIFE M2.9 — operator-reviewed manifest sync: content from locally synced Drive.
-- Never treat LOCAL_SYNC_HASH_VERIFIED as authenticated remote Drive readback.
BEGIN;
SET LOCAL lock_timeout='5s';
CREATE TEMP TABLE life_manifest_stage(
  artifact_id text,workspace_key text,drive_file_id text,drive_parent_id text,
  revision_ref text,sha256 text,artifact_kind text,title text,subject text,
  source_session_ref text,adapter_id text,evidence_status text
) ON COMMIT DROP;
INSERT INTO life_manifest_stage VALUES
{csv};
DO $check$
BEGIN
 IF EXISTS (
   SELECT 1 FROM life_manifest_stage s
   LEFT JOIN life.workspace_registry w ON w.workspace_key=s.workspace_key
   WHERE w.workspace_key IS NULL OR w.canonical_drive_folder_id<>s.drive_parent_id
 ) THEN
   RAISE EXCEPTION 'Workspace not present or parent Drive ID conflict';
 END IF;
 IF EXISTS (
   SELECT 1 FROM life_manifest_stage s
   JOIN life.workspace_artifact_index a ON a.drive_file_id=s.drive_file_id
   WHERE a.workspace_key<>s.workspace_key OR a.sha256<>s.sha256
         OR a.drive_parent_id<>s.drive_parent_id OR a.title<>s.title
 ) THEN
   RAISE EXCEPTION 'Existing artifact conflict: requires explicit reconciliation';
 END IF;
END
$check$;
INSERT INTO life.workspace_artifact_index
 (artifact_id,workspace_key,drive_file_id,drive_parent_id,revision_ref,sha256,
  artifact_kind,title,subject,source_session_ref,adapter_id,evidence_status)
SELECT artifact_id,workspace_key,drive_file_id,drive_parent_id,revision_ref,sha256,
       artifact_kind,title,subject,source_session_ref,adapter_id,evidence_status
FROM life_manifest_stage
ON CONFLICT(drive_file_id) DO NOTHING;
SELECT 'STAGED=' || count(*) FROM life_manifest_stage;
SELECT 'CATALOG_TOTAL=' || count(*) FROM life.workspace_artifact_index;
COMMIT;
"""


def main() -> None:
    ap=argparse.ArgumentParser()
    ap.add_argument("manifest",type=Path)
    ap.add_argument("--output",type=Path)
    args=ap.parse_args()
    entries=scan_manifest(args.manifest)
    sql=render_sql(entries)
    for item in entries:
        print(f"SCAN {item.workspace_key} {item.title} {item.size}B sha256={item.digest[:16]}")
    print(f"SCANNED={len(entries)} TOTAL_BYTES={sum(x.size for x in entries)}")
    if args.output:
        args.output.write_text(sql,encoding="utf-8")
        print(f"SQL_PLAN={args.output}")


if __name__ == "__main__":
    main()
