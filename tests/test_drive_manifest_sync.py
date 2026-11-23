from hashlib import sha256
import json

import pytest
from life_mcp.drive_manifest_sync import scan_manifest, render_sql, sql_literal


def manifest(tmp_path, *, filename="lesson.txt", file_id="drive-1", kind="transcript"):
    folder = tmp_path / "src"
    folder.mkdir()
    (folder / filename).write_text("conteudo da aula",encoding="utf-8")
    path=tmp_path/"manifest.json"
    path.write_text(json.dumps({"schema":"life.drive.sync.manifest.v1",
        "roots":[{"workspace_key":"knowledge.courses.languages.english.unb",
                 "folder_id":"drive-folder-1","root":str(folder),
                 "files":[[filename,file_id,kind]]}]}),encoding="utf-8")
    return path


def test_scan_then_generate_reviewable_transaction(tmp_path):
    m=manifest(tmp_path)
    items=scan_manifest(m)
    assert len(items)==1
    assert items[0].digest==sha256(b"conteudo da aula").hexdigest()
    sql=render_sql(items)
    assert "BEGIN;" in sql and "COMMIT;" in sql
    assert "LOCAL_SYNC_HASH_VERIFIED" in sql
    assert "RAISE EXCEPTION 'Existing artifact conflict" in sql
    assert "ON CONFLICT(drive_file_id) DO NOTHING" in sql


def test_does_not_grant_access_based_on_path(tmp_path):
    m=manifest(tmp_path)
    data=json.loads(m.read_text(encoding="utf-8"))
    data["roots"][0]["files"]=[["../secret.txt","drive-1","document"]]
    m.write_text(json.dumps(data),encoding="utf-8")
    with pytest.raises(ValueError):
        scan_manifest(m)


def test_mismatched_name_does_not_get_indexed(tmp_path):
    m=manifest(tmp_path)
    data=json.loads(m.read_text(encoding="utf-8"))
    data["roots"][0]["files"][0][0]="missing.txt"
    m.write_text(json.dumps(data),encoding="utf-8")
    with pytest.raises(ValueError):
        scan_manifest(m)


def test_reject_duplicate_ids(tmp_path):
    m=manifest(tmp_path)
    data=json.loads(m.read_text(encoding="utf-8"))
    data["roots"][0]["files"].append(["lesson.txt","drive-1","document"])
    m.write_text(json.dumps(data),encoding="utf-8")
    with pytest.raises(ValueError):
        scan_manifest(m)


def test_escapes_sql_literals():
    assert sql_literal("d'agua")=="'d''agua'"
    with pytest.raises(ValueError):
        sql_literal("evil\\x00".replace("\\x00","\x00"))


def test_reject_oversized_file(tmp_path):
    m=manifest(tmp_path)
    with pytest.raises(ValueError):
        scan_manifest(m,max_file_bytes=5)
