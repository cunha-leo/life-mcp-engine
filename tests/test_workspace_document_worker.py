import io
import hashlib
import zipfile

import pytest

from life_mcp.workspace_document_worker import (
    InvalidDocument, extract_docx, extract_markdown, make_segments,
    validate_candidate, insert_sql, WORD_MIME
)


def fixture_docx():
    xml='''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
    <w:body><w:p><w:r><w:t>Primeira aula</w:t></w:r></w:p>
    <w:p><w:r><w:t>Dados e contexto</w:t></w:r></w:p></w:body></w:document>'''
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr("word/document.xml",xml)
    return out.getvalue()


def row(bytes_len):
    return {
        "drive_file_id":"1ksHsEUh5uQ1fFuV31sqw0nSvVuSFxTrH",
        "drive_version":"12",
        "source_name":"curso's doc.docx",
        "source_mime":WORD_MIME,
        "workspace_key":"knowledge.exploration.automation.automatiklabs",
        "source_bytes":bytes_len,
    }


def test_docx_extracts_paragraphs_without_executing_embedded_files():
    raw=fixture_docx()
    content=extract_docx(raw)
    assert "Primeira aula" in content
    assert "Dados e contexto" in content
    chunks=make_segments(content)
    assert chunks and len(chunks[0])<12000


def test_markdown_utf8_and_empty_file_rejected():
    assert extract_markdown(b"\xef\xbb\xbf# Aula\r\nContexto")=="# Aula\nContexto"
    with pytest.raises(InvalidDocument):
        extract_markdown(b"\x00")
    with pytest.raises(InvalidDocument):
        extract_markdown(b"\xff")


def test_no_unsafe_docx_xml_without_main_body():
    empty=io.BytesIO()
    with zipfile.ZipFile(empty,"w") as z:
        z.writestr("word/notes.xml","garbage")
    with pytest.raises(InvalidDocument):
        extract_docx(empty.getvalue())


def test_invalid_metadata_never_reaches_sql():
    obj=row(100)
    validate_candidate(obj)
    with pytest.raises(InvalidDocument):
        validate_candidate({**obj,"drive_file_id":"../escape"})
    with pytest.raises(InvalidDocument):
        validate_candidate({**obj,"source_mime":"application/x-shellscript"})


def test_generated_sql_is_transactional_and_preserves_provenance():
    raw=fixture_docx()
    body=extract_docx(raw)
    r=row(len(raw))
    sql=insert_sql(r,raw,body,make_segments(body))
    assert "BEGIN;" in sql and "COMMIT;" in sql
    assert "life.workspace_document_revisions" in sql
    assert "knowledge.exploration.automation.automatiklabs" in sql
    assert "curso''s doc.docx" in sql
    assert hashlib.sha256(raw).hexdigest() in sql
    assert "Source workspace or revision no longer current" in sql


def test_chunking_protects_segment_size():
    chunks=make_segments("palavra"*5000)
    assert chunks and max(map(len,chunks))<=12000
