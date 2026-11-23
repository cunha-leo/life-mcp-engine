import pytest

from life_mcp.recovery_worker import (
    MAX_ZIP_BYTES, PendingRelease, UnsafeRelease, check_candidate_record,
    validate_release, db_literal
)


def release(name="LIFE-MCP-MVP-BLUEPRINT-R16-2026-11-24.zip", *,
            digest="a"*64, size=8192, status="COPIED_VERIFIED",
            latest="R16"):
    return {
        "schema": "life.recovery.manifest.v1",
        "latest_version": latest,
        "latest_file": "LIFE-MCP-LATEST.zip",
        "latest_original": name,
        "files": [{"file": name, "sha256": digest,
                   "bytes": size, "status": status}],
    }


def test_release_requires_canonical_manifest_hash_and_release_state():
    name="LIFE-MCP-MVP-BLUEPRINT-R16-2026-11-24.zip"
    validate_release(release(),filename=name,sha256="a"*64,size=8192,version=16)
    validate_release(release(status="COPIED_VERIFIED_LOCAL"),
                     filename=name,sha256="a"*64,size=8192,version=16)
    with pytest.raises(UnsafeRelease):
        validate_release(release(),filename=name,sha256="b"*64,size=8192,version=16)
    with pytest.raises(UnsafeRelease):
        validate_release(release(),filename=name,sha256="a"*64,size=8193,version=16)
    with pytest.raises(PendingRelease):
        validate_release(release(status="UPLOADING"),filename=name,
                         sha256="a"*64,size=8192,version=16)
    with pytest.raises(PendingRelease):
        validate_release(release(latest="R15"),filename=name,
                         sha256="a"*64,size=8192,version=16)


def test_unsupported_names_and_external_candidates_rejected():
    with pytest.raises(UnsafeRelease):
        check_candidate_record({
            "file_name": "../../R16.zip", "drive_file_id": "something",
            "version_number": 16, "file_size": 1000})
    with pytest.raises(UnsafeRelease):
        check_candidate_record({
            "file_name":"LIFE-MCP-MVP-BLUEPRINT-R16-2026-11-24.zip",
            "drive_file_id":"not safe id?","version_number":16,"file_size":8192})
    with pytest.raises(UnsafeRelease):
        check_candidate_record({
            "file_name":"LIFE-MCP-MVP-BLUEPRINT-R16-2026-11-24.zip",
            "drive_file_id":"safe-drive-id123","version_number":16,
            "file_size":MAX_ZIP_BYTES+1})


def test_sql_literals_are_escaped():
    assert db_literal("R16:'") == "'R16:'''"
    with pytest.raises(ValueError):
        db_literal("bad\x00")
