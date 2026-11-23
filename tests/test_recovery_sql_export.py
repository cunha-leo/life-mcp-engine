from pathlib import Path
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
        z.writestr("MANIFESTO-INTEGRIDADE-R10.json",'{"version":"R10"}')
        z.writestr("docs/a.md","# Summary\ntext\n## SQL\nSELECT 1;\n")
    output=tmp_path/"generated.sql"
    kwargs={"archive_uri":"https://drive.google.com/file/d/123/view",
            "policy_uri":"https://docs.google.com/document/d/abc/edit"}
    outcome=prepare_import(archive,output,**kwargs)
    first=output.read_text(encoding="utf-8")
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
