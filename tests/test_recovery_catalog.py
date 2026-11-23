import zipfile
import pytest
from life_mcp.recovery_catalog import build_catalog,split_document

def test_segments_code_fence():
    raw=b"# Intro\nHello\n## Design\n\x60\x60\x60python\n# not a header\nprint(1)\n\x60\x60\x60\n## Decision\nApproved\n"
    segments=split_document("docs/a.md",raw)
    assert len(segments)==3
    assert segments[1].heading=="Design"
    assert "# not a header" in segments[1].body
    assert all(x.document_sha256==segments[0].document_sha256 for x in segments)

def test_deterministic_offline_catalog(tmp_path):
    p=tmp_path/"R.zip"
    with zipfile.ZipFile(p,"w") as z:
        z.writestr("docs/a.md","# A\nHello\n## B\nWorld\n")
        z.writestr("src/code.py","print(1)")
        z.writestr("picture.png",bytes(range(256)))
    x=build_catalog(p)
    assert x==build_catalog(p)
    assert x["status"]=="PREPARED_NOT_INGESTED"
    assert x["segment_count"]==3
    assert len(x["skipped"])==1

def test_zip_traversal_denied(tmp_path):
    p=tmp_path/"bad.zip"
    with zipfile.ZipFile(p,"w") as z:z.writestr("../secret.md","bad")
    with pytest.raises(ValueError,match="Unsafe"):build_catalog(p)
