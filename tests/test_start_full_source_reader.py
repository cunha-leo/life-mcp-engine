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


def test_invalid_pdf_blocks_before_declaring_complete():
    raw=b"something"
    with pytest.raises(InvalidDocument,match="PDF"):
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


def test_markdown_relative_image_requires_authorized_resolution_and_vision():
    raw=b"# Guide\n![screen](images/step.png)\n<img src=\"images/callout.png\">"
    p=ContentFake(raw)
    p.resolve_image=lambda src,path:b"image-binary"
    result=read_verified(source=source(raw),ports=p)
    assert result.visual_complete
    assert [x[0] for x in p.inspections]==["images/step.png","images/callout.png"]
    assert "Inspected embedded image" in p.summaries[0]


@pytest.mark.parametrize("image",[
    "../private.png", "https://example.org/figure.png", "/absolute.png",
    "images/%2e%2e/private.png"
])
def test_markdown_rejects_unsafe_image_paths(image):
    raw=f"![screen]({image})".encode()
    p=ContentFake(raw)
    p.resolve_image=lambda src,path:b"fake"
    result=read_verified(source=source(raw),ports=p)
    assert not result.visual_complete
    assert not p.inspections


def test_pdf_extraction_inspects_every_rendered_page():
    pymupdf=pytest.importorskip("pymupdf")
    doc=pymupdf.open()
    for index in range(2):
        page=doc.new_page()
        page.insert_text((72,72),f"PDF content page {index+1}")
    raw=doc.tobytes()
    doc.close()
    p=ContentFake(raw,"report.pdf","application/pdf")
    result=read_verified(source=source(raw),ports=p)
    assert result.complete and result.visual_complete
    assert len(p.inspections)==2
    assert all(name.startswith("pdf/page-") for name,_ in p.inspections)
    assert "PDF content page 2" in p.summaries[0]


def test_pdf_page_with_uninspected_visuals_is_partial():
    pymupdf=pytest.importorskip("pymupdf")
    doc=pymupdf.open()
    doc.new_page()
    raw=doc.tobytes()
    doc.close()
    p=ContentFake(raw,"report.pdf","application/pdf",observed=False)
    result=read_verified(source=source(raw),ports=p)
    assert result.complete and not result.visual_complete


@pytest.mark.parametrize("suffix,mime",[
    (".png","image/png"),(".jpeg","image/jpeg"),(".webp","image/webp")
])
def test_standalone_image_needs_actual_inspection(suffix,mime):
    raw=b"image-content-bytes"
    p=ContentFake(raw,"figure"+suffix,mime)
    result=read_verified(source=source(raw),ports=p)
    assert result.complete and result.visual_complete
    assert p.inspections==[("figure"+suffix,len(raw))]
    assert "Inspected embedded image" in p.summaries[0]
    p=ContentFake(raw,"figure"+suffix,mime,observed=False)
    result=read_verified(source=source(raw),ports=p)
    assert result.complete and not result.visual_complete
