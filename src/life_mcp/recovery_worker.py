"""LIFE R<n> automated ingestion from approved Drive Recovery manifest.

Administrative daemon, NOT a public MCP write tool. Reads read-only Drive via
rclone, verifies the canonical manifest and EVERY ZIP entry, checks predecessor,
backs up PostgreSQL, applies generated SQL in one transaction, verifies counts,
then updates the candidate status. No ZIP-provided shell or SQL is executed.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import zipfile

from .recovery_sql_export import prepare_import, predecessor_sha, verified_manifest

RECOVERY_FOLDER = "upexnote-drive:LIFE/00-Core/MemoryIA/Recovery"
POLICY_URI = "https://drive.google.com/file/d/1vkjGh8BcSdcjz2hbOUjvrC4IOzJMCOXa/view"
NAME = re.compile(r"LIFE-MCP-MVP-BLUEPRINT-(R[0-9]+)-[0-9]{4}-[0-9]{2}-[0-9]{2}[.]zip")
SHA = re.compile(r"^[a-f0-9]{64}$")
MAX_ZIP_BYTES = 200 * 1024 * 1024
MAX_UNPACKED_BYTES = 1024 * 1024 * 1024


def database_name() -> str:
    name=os.environ.get("LIFE_RECOVERY_DATABASE","life_mcp_db")
    if not re.fullmatch(r"life_mcp_[a-z0-9_]{2,60}",name):
        raise ValueError("Invalid LIFE database name")
    return name


class PendingRelease(Exception):
    """A Drive candidate is not yet an authorized, complete release."""


class UnsafeRelease(Exception):
    """The Drive metadata/ZIP or integrity evidence is inconsistent."""


def validate_release(manifest: dict, *, filename: str, sha256: str,
                     size: int, version: int) -> None:
    if not isinstance(manifest, dict) or manifest.get("schema") != "life.recovery.manifest.v1":
        raise UnsafeRelease("Invalid canonical Recovery manifest schema")
    if not NAME.fullmatch(filename) or filename.split("-R", 1)[1].split("-")[0] != str(version):
        raise UnsafeRelease("Candidate name/version mismatch")
    if not SHA.fullmatch(sha256) or size <= 0 or size > MAX_ZIP_BYTES:
        raise UnsafeRelease("Invalid archive digest or size")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise UnsafeRelease("Missing canonical manifest files")
    matches = [r for r in files if isinstance(r, dict) and r.get("file") == filename]
    if not matches:
        raise PendingRelease("Candidate not yet present in canonical manifest")
    if len(matches) != 1:
        raise UnsafeRelease("Duplicate candidate in canonical manifest")
    record = matches[0]
    if record.get("sha256") != sha256 or record.get("bytes") != size:
        raise UnsafeRelease("Canonical manifest hash/size mismatch")
    if record.get("status") not in {"COPIED_VERIFIED", "COPIED_VERIFIED_LOCAL", "VERIFIED"}:
        raise PendingRelease("Candidate not yet released by Recovery maintainer")
    latest = manifest.get("latest_version")
    if not isinstance(latest, str) or not re.fullmatch(r"R[0-9]+", latest):
        raise UnsafeRelease("Invalid latest manifest version")
    if version > int(latest[1:]):
        raise PendingRelease("Release exceeds current canonical manifest")


def guard_archive(path: Path) -> None:
    if path.stat().st_size > MAX_ZIP_BYTES or path.stat().st_size < 100:
        raise UnsafeRelease("Archive outside size limits")
    with zipfile.ZipFile(path) as z:
        members = [i for i in z.infolist() if not i.is_dir()]
        if len(members) > 10000 or sum(i.file_size for i in members) > MAX_UNPACKED_BYTES:
            raise UnsafeRelease("Archive expanded size limit exceeded")
        for i in members:
            pure = PurePosixPath(i.filename)
            if (i.file_size > MAX_ZIP_BYTES or i.filename.startswith("/")
                    or ".." in pure.parts or "\\" in i.filename or "\x00" in i.filename):
                raise UnsafeRelease("Unsafe archive member")
            if i.compress_size == 0 and i.file_size > 0:
                raise UnsafeRelease("Unexpected ZIP compression")


def run(args: list[str], *, input_bytes: bytes | None = None,
        timeout: int = 600) -> bytes:
    completed = subprocess.run(args, input=input_bytes, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=timeout, check=False)
    if completed.returncode:
        raise RuntimeError(f"Command failed ({args[0]}), status {completed.returncode}")
    return completed.stdout


def psql(db_container: str, sql: str) -> str:
    return run(["docker","exec","-i",db_container,"psql","-X","-v",
                "ON_ERROR_STOP=1","-U","postgres","-d",database_name(),"-At"],
               input_bytes=sql.encode(),timeout=300).decode().strip()


def db_literal(value: str) -> str:
    if "\x00" in value:
        raise ValueError("NUL in SQL parameter")
    return "'" + value.replace("'", "''") + "'"


def update_candidate(db: str, drive_id: str, drive_version: str,
                     state: str, error_code: str | None = None) -> None:
    allowed = {"VERIFYING","VERIFIED","INGESTING","VALIDATED",
               "RETRY","QUARANTINED","ALREADY_CATALOGED"}
    if state not in allowed:
        raise ValueError("Invalid candidate status")
    error = db_literal(error_code) if error_code else "NULL"
    psql(db, "UPDATE life.recovery_ingest_candidates SET status="
         + db_literal(state) + ",last_error_code=" + error
         + ",last_observed_at=now() WHERE drive_file_id="
         + db_literal(drive_id) + " AND drive_version="
         + db_literal(drive_version) + ";")


def candidates(db: str) -> list[dict]:
    # A crashed process may leave an intermediate state. Recover it only
    # after the lease expires, under this worker's single-instance OS lock.
    psql(db, "UPDATE life.recovery_ingest_candidates SET status='RETRY', "
         "last_error_code='INTERRUPTED_PROCESS',last_observed_at=now() "
         "WHERE status IN ('VERIFYING','VERIFIED','INGESTING') "
         "AND last_observed_at < now()-interval '2 hours';")
    sql = ("SELECT coalesce(json_agg(x),'[]'::json)::text FROM ("
           "SELECT drive_file_id,drive_version,file_name,version_number,file_size "
           "FROM life.recovery_ingest_candidates "
           "WHERE status IN ('DISCOVERED','RETRY') "
           "ORDER BY version_number ASC,first_observed_at ASC LIMIT 20) x;")
    return json.loads(psql(db,sql) or "[]")


def check_candidate_record(rec: dict) -> tuple[str, int]:
    name = rec["file_name"]
    match = NAME.fullmatch(name)
    if not match or not re.fullmatch(r"[A-Za-z0-9_-]{6,256}",rec["drive_file_id"]):
        raise UnsafeRelease("Invalid Drive candidate metadata")
    if not isinstance(rec["version_number"],int) or rec["version_number"]<10:
        raise UnsafeRelease("Unsupported Recovery version")
    if int(match.group(1)[1:]) != rec["version_number"]:
        raise UnsafeRelease("Version/name mismatch")
    if not isinstance(rec.get("file_size"),int) or rec["file_size"]>MAX_ZIP_BYTES:
        raise UnsafeRelease("Untrusted candidate file size")
    return match.group(1), rec["version_number"]


def process(db: str, manifest: dict, rec: dict, *, stage: Path) -> str:
    release, number = check_candidate_record(rec)
    name = rec["file_name"]
    record = next((r for r in manifest.get("files",[])
                   if isinstance(r,dict) and r.get("file")==name),None)
    if record is None:
        raise PendingRelease("Waiting for canonical release manifest")
    if not SHA.fullmatch(str(record.get("sha256",""))):
        raise UnsafeRelease("No trusted archive digest")
    validate_release(manifest, filename=name,sha256=record["sha256"],
                     size=record["bytes"],version=number)
    archive = stage / name
    update_candidate(db,rec["drive_file_id"],rec["drive_version"],"VERIFYING")
    run(["rclone","copyto",RECOVERY_FOLDER+"/"+name,str(archive),
         "--retries","3","--low-level-retries","5","--log-level","ERROR"],timeout=600)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if archive.stat().st_size != record["bytes"] or digest != record["sha256"]:
        raise UnsafeRelease("Downloaded archive differs from Recovery manifest")
    guard_archive(archive)
    zip_manifest, _ = verified_manifest(archive,release)
    predecessor_sha(zip_manifest,release)
    sql_path = stage / (release+".private.sql")
    details=prepare_import(archive,sql_path,
        archive_uri="https://drive.google.com/file/d/"+rec["drive_file_id"]+"/view",
        policy_uri=POLICY_URI,version=release)
    update_candidate(db,rec["drive_file_id"],rec["drive_version"],"VERIFIED")
    # Permanent dump is retained before writes, even if subsequent SQL fails.
    backup = "/root/life-mcp-backups/auto_pre_"+database_name()+"_"+release+"_"+digest[:16]+".dump"
    # Replaying a failed candidate must reuse a previously verified backup,
    # never replace it with a post-import database snapshot.
    if not os.path.exists(backup):
        fresh=backup+".partial"
        if os.path.exists(fresh):
            os.unlink(fresh)  # crashed prior attempt, protected by process lock
        with open(fresh,"xb") as fd:
            fd.write(run(["docker","exec",db,"pg_dump","-U","postgres","-d",
                          database_name(),"-Fc"],timeout=300))
        os.chmod(fresh,0o600)
        with open(fresh,"rb") as fd:
            subprocess.run(["docker","exec","-i",db,"pg_restore","-l"],
                           stdin=fd,stdout=subprocess.DEVNULL,check=True,timeout=60)
        os.rename(fresh,backup)
    with open(backup,"rb") as fd:
        subprocess.run(["docker","exec","-i",db,"pg_restore","-l"],
                       stdin=fd,stdout=subprocess.DEVNULL,check=True,timeout=60)
    update_candidate(db,rec["drive_file_id"],rec["drive_version"],"INGESTING")
    with sql_path.open("rb") as fd:
        result=subprocess.run(["docker","exec","-i",db,"psql","-X","-q",
                   "-v","ON_ERROR_STOP=1","-U","postgres","-d",database_name()],
                   stdin=fd,stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,timeout=600,check=False)
    if result.returncode:
        raise RuntimeError("Transactional Recovery SQL import failed")
    count=psql(db,"SELECT count(*) FROM life.recovery_packages WHERE recovery_key="
               +db_literal(release+":"+digest)+";")
    if count != "1":
        raise RuntimeError("Recovery row not found after SQL commit")
    segments=psql(db,"SELECT count(*) FROM life.artifact_segments s "
        "JOIN life.artifact_revisions r USING(artifact_revision_id) "
        "JOIN life.artifacts a USING(artifact_id) "
        "JOIN life.ingestion_sources i ON i.source_id=a.source_id "
        "WHERE i.source_key="+db_literal("RECOVERY:"+digest)+";")
    if int(segments) != details["segments"]:
        raise RuntimeError("Recovery segments not verified on readback")
    update_candidate(db,rec["drive_file_id"],rec["drive_version"],"VALIDATED")
    return f"{release} validated; {segments} segments"


def execute() -> int:
    names = run(["docker","ps","--format","{{.Names}}"]).decode().splitlines()
    db = [name for name in names
          if re.fullmatch(r"ai-hub_life-mcp-db[.]\d+[.][a-z0-9]+",name)]
    if len(db)!=1:
        raise RuntimeError("Exactly one LIFE PostgreSQL container required")
    dbname = db[0]
    pending=candidates(dbname)
    if not pending:
        print("RECOVERY_IMPORT_IDLE_NO_PENDING")
        return 0
    with tempfile.TemporaryDirectory(prefix="life-recovery-import-",
                                     dir="/root/life-mcp-backups") as t:
        stage=Path(t)
        os.chmod(stage,0o700)
        manifest_path=stage/"RECOVERY-MANIFEST.json"
        run(["rclone","copyto",RECOVERY_FOLDER+"/RECOVERY-MANIFEST.json",
             str(manifest_path),"--log-level","ERROR"],timeout=180)
        manifest=json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        failures=0
        for rec in pending:
            try:
                print(process(dbname,manifest,rec,stage=stage))
            except PendingRelease:
                update_candidate(dbname,rec["drive_file_id"],rec["drive_version"],
                                 "RETRY","WAIT_RELEASE_MANIFEST")
                failures+=1
            except UnsafeRelease:
                update_candidate(dbname,rec["drive_file_id"],rec["drive_version"],
                                 "QUARANTINED","INTEGRITY_REJECTED")
                failures+=1
            except Exception:
                update_candidate(dbname,rec["drive_file_id"],rec["drive_version"],
                                 "RETRY","PROCESSING_FAILED")
                failures+=1
        print(f"RECOVERY_WORKER_DONE checked={len(pending)} failed={failures}")
        return 1 if failures else 0


def main():
    import fcntl
    os.umask(0o077)
    with open("/run/lock/life-recovery-import.lock","w") as lock:
        try:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print("RECOVERY_WORKER_ALREADY_RUNNING")
            return
        raise SystemExit(execute())


if __name__ == "__main__":
    main()
