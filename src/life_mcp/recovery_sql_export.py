"""Prepare privileged, transactional SQL for Recovery ingest. No DB connection or side effects.

This is intentionally NOT exposed as an MCP tool. The generated SQL may contain
private Recovery text and must be handled as sensitive temporary data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import uuid
import zipfile
from pathlib import Path

from .recovery_catalog import build_catalog


def sql_literal(value: object) -> str:
    text = str(value)
    if "\x00" in text:
        raise ValueError("NUL character not allowed")
    return "'" + text.replace("'", "''") + "'"


def stable_uuid(value: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "life:recovery:" + value))


def discover_version(archive: Path) -> str:
    """Discover the highest top-level numbered Recovery manifest without an allowlist."""
    with zipfile.ZipFile(archive) as z:
        versions = []
        for name in z.namelist():
            match = re.fullmatch(r"MANIFESTO-INTEGRIDADE-(R[0-9]+(?:\.[0-9]+)?)\.json", name)
            if match:
                versions.append(match.group(1))
    if not versions:
        raise ValueError("Recovery manifest missing")
    return max(versions, key=lambda v: tuple(int(n) for n in v[1:].split(".")))


def verified_manifest(archive: Path, version: str) -> tuple[dict, str]:
    if not re.fullmatch(r"R[0-9]+(?:\.[0-9]+)?", version):
        raise ValueError("Invalid Recovery version")
    name = f"MANIFESTO-INTEGRIDADE-{version}.json"
    with zipfile.ZipFile(archive) as z:
        try:
            raw = z.read(name)
        except KeyError as exc:
            raise ValueError(f"{version} manifest missing") from exc
        manifest = json.loads(raw)
        members = [i.filename for i in z.infolist() if not i.is_dir()]
        records = manifest.get("files", manifest.get("entries"))
        if not isinstance(records, list):
            raise ValueError("Unsupported Recovery manifest inventory layout")
        if any(not isinstance(r, dict) or not isinstance(r.get("path"), str)
               or not isinstance(r.get("sha256"), str)
               or not isinstance(r.get("bytes"), int) for r in records):
            raise ValueError("Invalid Recovery manifest record")
        declared = {record["path"]: record for record in records}
        if (
            manifest.get("version") != version
            or len(members) != len(set(members))
            or len(records) != len(declared)
            or set(declared) != set(members) - {name}
        ):
            raise ValueError("Recovery manifest inventory mismatch")
        for path, record in declared.items():
            data = z.read(path)
            if len(data) != record["bytes"] or hashlib.sha256(data).hexdigest() != record["sha256"]:
                raise ValueError("Recovery manifest member checksum mismatch")
    return manifest, hashlib.sha256(raw).hexdigest()


def predecessor_sha(manifest: dict, version: str) -> str | None:
    """Normalize known predecessor field names while preserving lineage."""
    candidates = [manifest.get(k) for k in
                  ("predecessor_sha256", "previous_sha256") if manifest.get(k)]
    if len(set(candidates)) > 1:
        raise ValueError("Conflicting predecessor hashes")
    prior = candidates[0] if candidates else None
    if version != "R10" and not prior:
        raise ValueError("Recovery predecessor hash missing")
    if prior and (not isinstance(prior, str) or not re.fullmatch(r"[0-9a-f]{64}", prior)):
        raise ValueError("Invalid Recovery predecessor hash")
    return prior

def prepare_import(
    archive: Path,
    output: Path,
    *,
    archive_uri: str,
    policy_uri: str,
    version: str | None = None,
) -> dict:
    """Write SQL but never connect or execute. Admin operator applies separately."""
    if not archive_uri.startswith("https://") or not policy_uri.startswith("https://"):
        raise ValueError("Verified HTTPS Drive/policy references are required")
    version = version or discover_version(archive)
    manifest, manifest_sha = verified_manifest(archive, version)
    prior = predecessor_sha(manifest, version)
    catalog = build_catalog(archive)
    if not catalog["segments"]:
        raise ValueError("No readable Recovery content")
    key = catalog["archive_sha256"]
    project = stable_uuid("project:life-core-recovery")
    source = stable_uuid("source:" + key)
    run = stable_uuid("run:" + key)
    zip_artifact = stable_uuid("artifact:" + key + ":__archive__")
    zip_revision = stable_uuid("revision:" + key + ":__archive__")
    package_id = stable_uuid("recovery:" + key)
    predecessor = sql_literal(stable_uuid("recovery:" + prior)) if prior else "NULL"
    q = sql_literal
    rows: list[str] = [
        r"\set ON_ERROR_STOP on",
        "BEGIN;",
        "SET LOCAL standard_conforming_strings = on;",
        "SET LOCAL lock_timeout = '10s';",
        "SET LOCAL statement_timeout = '180s';",
        "SELECT pg_advisory_xact_lock(88213333);",
        "INSERT INTO life.projects(project_id,project_key,domain,scope_manifest_ref,"
        "current_policy_version,lifecycle_state) VALUES (" +
        ",".join(map(q, [project, "LIFE-CORE-RECOVERY", "LIFE", policy_uri,
                         "RECOVERY-R10-V1", "IN_PROGRESS"])) +
        ") ON CONFLICT DO NOTHING;",
        "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM life.projects WHERE project_id=" +
        q(project) + "::uuid AND project_key='LIFE-CORE-RECOVERY' "
        "AND current_policy_version='RECOVERY-R10-V1') THEN "
        "RAISE EXCEPTION 'Recovery project mismatch'; END IF; END $$;",
        "INSERT INTO life.ingestion_sources(source_id,source_key,provider,source_kind,"
        "canonical_scope,source_uri,policy_ref,enabled) VALUES (" +
        ",".join(map(q, [source, "RECOVERY:" + key, "GoogleDrive", "recovery_zip",
                         "LIFE-CORE-RECOVERY", archive_uri, policy_uri, False])) +
        ") ON CONFLICT DO NOTHING;",
        "INSERT INTO life.capture_runs(capture_run_id,source_id,trigger_kind,status,"
        "output_ref,run_metadata,finished_at) VALUES (" +
        ",".join([q(run), q(source), q("AUTHORIZED_ADMIN_IMPORT"), q("COMPLETED"),
                  q("archive:" + key), q(json.dumps({
                      "archive_sha256": key, "archive_name": archive.name,
                      "segment_count": catalog["segment_count"],
                      "catalog_schema": catalog["schema"]})) + "::jsonb", "now()"]) +
        ") ON CONFLICT DO NOTHING;",
        "INSERT INTO life.artifacts(artifact_id,source_id,project_id,kind,canonical_ref,"
        "classification) VALUES (" +
        ",".join(map(q, [zip_artifact, source, project, "recovery_archive",
                         "__archive__", "internal"])) +
        ") ON CONFLICT DO NOTHING;",
        "INSERT INTO life.artifact_revisions(artifact_revision_id,artifact_id,revision_ref,"
        "sha256,size_bytes,capture_run_id,storage_ref,extraction_status) VALUES (" +
        ",".join([q(zip_revision), q(zip_artifact), q(version), q(key),
                  str(archive.stat().st_size), q(run), q(archive_uri), q("CATALOGED")]) +
        ") ON CONFLICT DO NOTHING;",
        "INSERT INTO life.recovery_packages(recovery_id,recovery_key,project_id,"
        "artifact_revision_id,manifest_sha256,status,predecessor_id) VALUES (" +
        ",".join([*map(q, [package_id, version + ":" + key, project,
                         zip_revision, manifest_sha, "CATALOGED"]), predecessor]) +
        ") ON CONFLICT DO NOTHING;",
    ]
    if prior:
        rows.append("DO $life_recovery_check$ BEGIN IF NOT EXISTS (SELECT 1 FROM life.recovery_packages "
                    "WHERE recovery_id=" + predecessor + "::uuid) THEN "
                    "RAISE EXCEPTION 'Recovery predecessor not ingested: " + prior + "'; "
                    "END IF; END $life_recovery_check$;")
    documents: dict[str, str] = {}
    for segment in catalog["segments"]:
        path, doc_hash = segment["source_path"], segment["document_sha256"]
        if path in documents and documents[path] != doc_hash:
            raise ValueError("Document checksum collision")
        documents[path] = doc_hash
    for path, doc_hash in sorted(documents.items()):
        artifact = stable_uuid("artifact:" + key + ":" + path)
        revision = stable_uuid("revision:" + key + ":" + path)
        rows.append(
            "INSERT INTO life.artifacts(artifact_id,source_id,project_id,kind,"
            "canonical_ref,classification) VALUES (" +
            ",".join(map(q, [artifact, source, project, "recovery_document",
                             path, "internal"])) + ") ON CONFLICT DO NOTHING;")
        rows.append(
            "INSERT INTO life.artifact_revisions(artifact_revision_id,artifact_id,"
            "revision_ref,sha256,capture_run_id,storage_ref,extraction_status) VALUES (" +
            ",".join(map(q, [revision, artifact, version, doc_hash, run,
                             "zip:" + archive.name + "!/" + path, "SEGMENTED"])) +
            ") ON CONFLICT DO NOTHING;")
    revision_checks = [(zip_revision, key)]
    for path, doc_hash in sorted(documents.items()):
        revision_checks.append((stable_uuid("revision:" + key + ":" + path), doc_hash))
    checks = []
    for segment in catalog["segments"]:
        path = segment["source_path"]
        revision = stable_uuid("revision:" + key + ":" + path)
        sid = stable_uuid("segment:" + key + ":" + path + ":" + str(segment["index"]))
        rows.append(
            "INSERT INTO life.artifact_segments(segment_id,artifact_revision_id,"
            "ordinal,heading,category,content,segment_sha256) VALUES (" +
            ",".join([q(sid), q(revision), str(segment["index"]),
                      q(segment["heading"]), q(segment["category"]),
                      q(segment["body"]), q(segment["segment_sha256"])]) +
            ") ON CONFLICT DO NOTHING;")
        checks.append("(" + q(sid) + "::uuid," + q(segment["segment_sha256"]) + ")")
    # Hash-level check prevents silently accepting a conflicting idempotent replay.
    rows.extend([
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM (VALUES " +
        ",".join("(" + q(rid) + "::uuid," + q(digest) + ")" for rid, digest in revision_checks) +
        ") AS expected(id,digest) LEFT JOIN life.artifact_revisions r "
        "ON r.artifact_revision_id=expected.id WHERE r.artifact_revision_id IS NULL OR "
        "r.sha256<>expected.digest OR r.revision_ref IS DISTINCT FROM " + q(version) +
        " OR r.capture_run_id IS DISTINCT FROM " + q(run) + "::uuid) THEN "
        "RAISE EXCEPTION 'Recovery revision identity/hash mismatch'; END IF; END $$;",
        "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM life.recovery_packages WHERE recovery_id=" +
        q(package_id) + "::uuid AND recovery_key=" + q(version + ":" + key) +
        " AND manifest_sha256=" + q(manifest_sha) + " AND artifact_revision_id=" +
        q(zip_revision) + "::uuid AND project_id=" + q(project) +
        "::uuid AND predecessor_id IS NOT DISTINCT FROM " + predecessor +
        "::uuid) THEN RAISE EXCEPTION 'Recovery package identity/hash mismatch'; END IF; END $$;",
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM (VALUES " +
        ",".join(checks) +
        ") AS expected(id,digest) LEFT JOIN life.artifact_segments s "
        "ON s.segment_id=expected.id WHERE s.segment_id IS NULL OR "
        "s.segment_sha256<>expected.digest OR "
        "encode(sha256(convert_to(s.content, 'UTF8')), 'hex')<>expected.digest) THEN "
        "RAISE EXCEPTION 'Segment identity/hash mismatch'; END IF; END $$;",
        "DO $$ BEGIN IF (SELECT count(*) FROM life.artifact_segments s "
        "JOIN life.artifact_revisions r USING (artifact_revision_id) "
        "JOIN life.artifacts a USING (artifact_id) WHERE a.source_id=" +
        q(source) + "::uuid) <> " + str(len(checks)) +
        " THEN RAISE EXCEPTION 'Segment count mismatch'; END IF; END $$;",
        "SELECT (SELECT count(*) FROM life.artifact_segments s "
        "JOIN life.artifact_revisions r USING (artifact_revision_id) "
        "JOIN life.artifacts a USING (artifact_id) WHERE a.source_id=" +
        q(source) + "::uuid) AS recovery_segments;",
        "COMMIT;",
    ])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(("\n".join(rows) + "\n").encode("utf-8"))
    return {
        "status": "PREPARED_ADMIN_IMPORT_SQL_NOT_EXECUTED",
        "archive_sha256": key, "documents": len(documents),
        "segments": len(checks), "version": version, "sql_bytes": output.stat().st_size,
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--archive-uri", required=True)
    p.add_argument("--policy-uri", required=True)
    p.add_argument("--version", default=None, help="Optional; otherwise detected from ZIP manifest")
    args = p.parse_args()
    print(json.dumps(prepare_import(args.archive, args.output,
                                    archive_uri=args.archive_uri,
                                    policy_uri=args.policy_uri, version=args.version)))


if __name__ == "__main__":
    main()
