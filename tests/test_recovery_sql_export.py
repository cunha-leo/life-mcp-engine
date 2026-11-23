import hashlib
import json
import zipfile
import pytest
from life_mcp.recovery_sql_export import prepare_import,sql_literal,stable_uuid


def test_sql_literal_safe():
    assert sql_literal("O'Brien")== "'O''Brien'"
    with pytest.raises(ValueError,match="NUL"):
        sql_literal("bad\x00string")


def test_import_generator_is_offline_and_idempotent(tmp_path):
    archive=tmp_path/"LIFE-R10.zip"
    with zipfile.ZipFile(archive,"w") as z:
        data = b"# Summary\ntext\n## SQL\nSELECT 1;\n"
        z.writestr("docs/a.md", data)
        z.writestr("MANIFESTO-INTEGRIDADE-R10.json", json.dumps({
            "version": "R10",
            "files": [{"path": "docs/a.md", "bytes": len(data),
                       "sha256": hashlib.sha256(data).hexdigest()}],
        }))
    output=tmp_path/"generated.sql"
    kwargs={"archive_uri":"https://drive.google.com/file/d/123/view",
            "policy_uri":"https://docs.google.com/document/d/abc/edit"}
    outcome=prepare_import(archive,output,**kwargs)
    first=output.read_text(encoding="utf-8")
    assert b"# Summary\ntext\n" in output.read_bytes()
    assert outcome["status"]=="PREPARED_ADMIN_IMPORT_SQL_NOT_EXECUTED"
    assert outcome["segments"] >= 3
    assert "BEGIN;" in first and "COMMIT;" in first
    assert "ON CONFLICT DO NOTHING" in first
    assert "Segment identity/hash mismatch" in first
    assert "SELECT 1;" in first
    assert prepare_import(archive,output,**kwargs)==outcome
    assert output.read_text(encoding="utf-8")==first
    assert stable_uuid("sample")==stable_uuid("sample")


def test_missing_manifest_rejected(tmp_path):
    archive=tmp_path/"r10.zip"
    with zipfile.ZipFile(archive,"w") as z:
        z.writestr("docs/a.md","# A\ntext")
    with pytest.raises(ValueError,match="manifest missing"):
        prepare_import(archive,tmp_path/"out.sql",
                       archive_uri="https://drive.google.com/file/d/123/view",
                       policy_uri="https://docs.google.com/document/d/abc/edit")


def test_r11_manifest_and_predecessor(tmp_path):
    archive = tmp_path / "LIFE-R11.zip"
    data = b"# R11\ntext"
    previous = "a" * 64
    manifest = {"version": "R11", "predecessor_sha256": previous, "files": [
        {"path": "a.md", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    ]}
    kwargs = {"archive_uri": "https://drive.google.com/file/d/123/view",
              "policy_uri": "https://docs.google.com/document/d/abc/edit", "version": "R11"}
    out = tmp_path / "out.sql"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("a.md", data)
        z.writestr("MANIFESTO-INTEGRIDADE-R11.json", json.dumps(manifest))
    prepare_import(archive, out, **kwargs)
    sql = out.read_text()
    assert "R11:" in sql
    revisions = [line for line in sql.splitlines() if line.startswith("INSERT INTO life.artifact_revisions")]
    assert len(revisions) == 3
    assert all(",'R11'," in line for line in revisions)
    assert stable_uuid("recovery:" + previous) in out.read_text()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("a.md", data + b"!")
        z.writestr("MANIFESTO-INTEGRIDADE-R11.json", json.dumps(manifest))
    with pytest.raises(ValueError, match="checksum mismatch"):
        prepare_import(archive, out, **kwargs)


def test_r15_entries_manifest_autodetect_and_predecessor(tmp_path):
    archive = tmp_path / "recovery.zip"
    document = b"# New R15\nAn example.\n"
    previous = "b" * 64
    manifest = {"version": "R15", "predecessor": "R14", "predecessor_sha256": previous,
                "entries": [{"path": "docs/new.md", "bytes": len(document),
                             "sha256": hashlib.sha256(document).hexdigest(), "origin": "R15"}]}
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("docs/new.md", document)
        z.writestr("MANIFESTO-INTEGRIDADE-R15.json", json.dumps(manifest))
    target = tmp_path / "r15.sql"
    kwargs = {"archive_uri": "https://drive.google.com/file/d/123/view",
              "policy_uri": "https://docs.google.com/document/d/abc/edit"}
    report = prepare_import(archive, target, **kwargs)
    sql = target.read_text(encoding="utf-8")
    assert report["version"] == "R15"
    assert stable_uuid("recovery:" + previous) in sql
    assert "Recovery predecessor not ingested" in sql
    assert "DO $life_recovery_check$ BEGIN" in sql
    assert prepare_import(archive, target, **kwargs) == report
    manifest["entries"][0]["sha256"] = "0" * 64
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("docs/new.md", document)
        z.writestr("MANIFESTO-INTEGRIDADE-R15.json", json.dumps(manifest))
    with pytest.raises(ValueError, match="checksum mismatch"):
        prepare_import(archive, target, **kwargs)


def test_future_version_is_not_rejected_by_allowlist(tmp_path):
    archive = tmp_path / "future.zip"
    content = b"# future\ntext"
    manifest = {"version": "R20", "predecessor_sha256": "c" * 64,
                "entries": [{"path": "a.md", "bytes": len(content),
                             "sha256": hashlib.sha256(content).hexdigest()}]}
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("a.md", content)
        z.writestr("MANIFESTO-INTEGRIDADE-R20.json", json.dumps(manifest))
    outcome = prepare_import(archive, tmp_path / "r20.sql",
                             archive_uri="https://drive.google.com/file/d/123/view",
                             policy_uri="https://docs.google.com/document/d/abc/edit")
    assert outcome["version"] == "R20"
