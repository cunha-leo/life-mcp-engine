from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from life_mcp.start_full_executor import Source
from life_mcp.start_full_source_reader import Downloaded, read_verified
from life_mcp.workspace_document_worker import InvalidDocument

WORKSPACE = "core.registry"


def source(raw):
    return Source(1,WORKSPACE,"drive:source-001","v3",sha256(raw).hexdigest())


class ContentFake:
    def __init__(self,raw,name="example.md",mime="text/markdown",observed=True):
        self.raw=raw
        self.name=name
        self.mime=mime
        self.observed=observed
        self.summaries=[]
        self.inspections=[]

    def download(self,src):
        return Downloaded(self.name,self.mime,"v3",self.raw)

    def summarize_complete_text(self,src,content):
        self.summaries.append(content)
        return "Synthesis from entire document: " + content[:100]

    def inspect_image(self,src,name,data):
        self.inspections.append((name,len(data)))
        return "Inspected embedded image" if self.observed else None


def test_markdown_full_bytes_and_sha_reproduced():
    raw=b"# Full document\nParagraph 1\nParagraph 2\n"
    p=ContentFake(raw)
    ev=read_verified(source=source(raw),ports=p)
    assert ev.complete and ev.visual_complete
    assert ev.digest==sha256(raw).hexdigest()
    assert p.summaries[0].endswith("Paragraph 2")


def test_markdown_external_image_is_not_falsely_inspected():
    raw=b"# Text\n![diagram](relative-image.png)"
    ev=read_verified(source=source(raw),ports=ContentFake(raw))
    assert ev.complete and not ev.visual_complete


def test_content_hash_mismatch_blocks_read():
    p=ContentFake(b"changed")
    with pytest.raises(ValueError,match="SHA-256"):
        read_verified(source=source(b"original"),ports=p)
    assert not p.summaries


def test_source_revision_mismatch_blocks_read():
    raw=b"# Test"
    p=ContentFake(raw)
    src=replace(source(raw),revision="v2")
    with pytest.raises(ValueError,match="revision"):
        read_verified(source=src,ports=p)


def test_unsupported_pdf_blocks_before_declaring_complete():
    raw=b"something"
    with pytest.raises(InvalidDocument,match="Unsupported"):
        read_verified(source=source(raw),
                      ports=ContentFake(raw,"report.pdf","application/pdf"))


def docx_sample(image=True):
    output=BytesIO()
    document=('<?xml version="1.0" encoding="UTF-8"?>'
              '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              '<w:body><w:p><w:r><w:t>Complete DOCX text</w:t></w:r></w:p></w:body></w:document>')
    with ZipFile(output,"w") as z:
        z.writestr("word/document.xml",document)
        if image:
            z.writestr("word/media/image1.png",b"image-data")
    return output.getvalue()


@pytest.mark.parametrize("observed,complete",[(True,True),(False,False)])
def test_docx_requires_actual_image_inspection(observed,complete):
    raw=docx_sample()
    p=ContentFake(raw,"evidence.docx",
                  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                  observed=observed)
    ev=read_verified(source=source(raw),ports=p)
    assert ev.complete and ev.visual_complete==complete
    assert p.inspections==[("word/media/image1.png",len(b"image-data"))]
    assert "Complete DOCX text" in p.summaries[0]


def test_docx_without_images_needs_no_vision():
    raw=docx_sample(image=False)
    p=ContentFake(raw,"evidence.docx",
                  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                  observed=False)
    ev=read_verified(source=source(raw),ports=p)
    assert ev.visual_complete and not p.inspections


def test_missing_summary_is_not_verified():
    raw=b"# Document"
    p=ContentFake(raw)
    p.summarize_complete_text=lambda src,text:""
    with pytest.raises(ValueError,match="synthesis"):
        read_verified(source=source(raw),ports=p)
