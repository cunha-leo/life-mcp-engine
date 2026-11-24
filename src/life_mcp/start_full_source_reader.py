"""Verified source reader: text extraction, raw SHA-256 and visual coverage.

The hosting adapter must provide independently authenticated bytes/revisions.
AI summarization and image inspection are explicit injected ports. No text
truncation or metadata-only acceptance is allowed by this reader.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit
import re
from typing import Protocol
from zipfile import ZipFile, BadZipFile

from .start_full_executor import Source, ReadEvidence
from .workspace_document_worker import extract_docx, extract_markdown, InvalidDocument

MAX_RAW_BYTES = 50 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\(([^)]*)\)")
HTML_IMAGE = re.compile(r"""<img\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\'][^>]*>""", re.IGNORECASE)
MAX_PDF_PAGES = 1500


@dataclass(frozen=True)
class Downloaded:
    name: str
    mime_type: str
    version: str
    data: bytes


class ContentPorts(Protocol):
    def download(self, source: Source) -> Downloaded: ...
    def summarize_complete_text(self, source: Source, content: str) -> str: ...
    def inspect_image(self, source: Source, image_name: str, data: bytes) -> str | None: ...
    def resolve_image(self, source: Source, relative_path: str) -> bytes | None: ...


def _docx_images(raw: bytes) -> tuple[tuple[str,bytes], ...]:
    try:
        with ZipFile(BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)>5000 or sum(i.file_size for i in infos)>200*1024*1024:
                raise InvalidDocument("Unsafe DOCX expansion")
            image_infos=[i for i in infos if i.filename.startswith("word/media/")
                         and not i.is_dir()]
            if any(i.file_size>MAX_IMAGE_BYTES for i in image_infos):
                raise InvalidDocument("Embedded image exceeds safety limit")
            return tuple((i.filename,z.read(i)) for i in image_infos)
    except (BadZipFile,RuntimeError) as exc:
        raise InvalidDocument("Invalid DOCX media package") from exc



def _markdown_images(source: Source, text: str, ports: ContentPorts) -> tuple[bool,tuple[str,...]]:
    refs = MARKDOWN_IMAGE.findall(text) + HTML_IMAGE.findall(text)
    notes=[]
    for original in refs:
        path = original.strip().split(" ",1)[0].strip("<>").strip()
        u = urlsplit(path)
        target = unquote(u.path)
        if not target or u.scheme or u.netloc or u.query or u.fragment:
            return False,()
        segments=PurePosixPath(target.replace("\\", "/")).parts
        if target.startswith("/") or ".." in segments:
            return False,()
        resolver=getattr(ports,"resolve_image",None)
        if resolver is None:
            return False,()
        raw=resolver(source,target)
        if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_IMAGE_BYTES:
            return False,()
        observation=ports.inspect_image(source,target,raw)
        if not isinstance(observation,str) or not observation.strip():
            return False,()
        notes.append(f'[image {target}] {observation}')
    return True,tuple(notes)


def _pdf_text_and_visual(source: Source, raw: bytes,
                         ports: ContentPorts) -> tuple[str,bool]:
    try:
        import pymupdf
    except ImportError as exc:
        raise InvalidDocument("PDF reader dependency unavailable") from exc
    try:
        doc=pymupdf.open(stream=raw,filetype="pdf")
        if doc.needs_pass or doc.page_count < 1 or doc.page_count > MAX_PDF_PAGES:
            raise InvalidDocument("PDF inaccessible or outside page limit")
        text_pages=[]
        visual_complete=True
        for n,page in enumerate(doc):
            body=page.get_text("text")
            # Always inspect rendered page for diagrams, tables and screenshots.
            # Text extraction alone cannot prove visual completeness.
            pix=page.get_pixmap(matrix=pymupdf.Matrix(1.25,1.25),alpha=False)
            if pix.width*pix.height > 12_000_000:
                raise InvalidDocument("PDF page exceeds render limit")
            image=pix.tobytes("png")
            if len(image)>MAX_IMAGE_BYTES:
                raise InvalidDocument("PDF page image exceeds limit")
            observation=ports.inspect_image(source,f"pdf/page-{n+1}.png",image)
            if not isinstance(observation,str) or not observation.strip():
                visual_complete=False
            text_pages.append(f"[page {n+1}]\n{body}\n[visual inspection] {observation or 'NOT INSPECTED'}")
        return "\\n\\n".join(text_pages),visual_complete
    except InvalidDocument:
        raise
    except Exception as exc:
        raise InvalidDocument("PDF extraction or page rendering failed") from exc
    finally:
        if "doc" in locals():
            doc.close()


def read_verified(*, source: Source, ports: ContentPorts) -> ReadEvidence:
    document=ports.download(source)
    if document.version != source.revision:
        raise ValueError("Source revision changed")
    raw=document.data
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_RAW_BYTES:
        raise ValueError("Source bytes missing or exceed size bound")
    digest=sha256(raw).hexdigest()
    if digest!=source.digest:
        raise ValueError("Source SHA-256 does not match manifest")
    name=document.name.lower()
    visual_complete=True
    if name.endswith(".md") and document.mime_type=="text/markdown":
        text=extract_markdown(raw)
        # Embedded/external markdown links require a separate authorized
        # image resolver: never infer their contents from alt text.
        visual_complete,visual_notes=_markdown_images(source,text,ports)
        if visual_notes:
            text=text+"\n"+"\n".join(visual_notes)
    elif (name.endswith(".docx") and
          document.mime_type=="application/vnd.openxmlformats-officedocument.wordprocessingml.document"):
        text=extract_docx(raw)
        images=_docx_images(raw)
        visual_notes=[]
        for image_name,image_bytes in images:
            observation=ports.inspect_image(source,image_name,image_bytes)
            if not observation or not observation.strip():
                visual_complete=False
            else:
                visual_notes.append(f"[embedded image {image_name}] {observation}")
        text=text+"\n"+"\n".join(visual_notes)
    elif ((name.endswith(".png") and document.mime_type=="image/png") or
          (name.endswith((".jpg",".jpeg")) and document.mime_type=="image/jpeg") or
          (name.endswith(".webp") and document.mime_type=="image/webp")):
        observation=ports.inspect_image(source,document.name,raw)
        visual_complete=isinstance(observation,str) and bool(observation.strip())
        text=f"[standalone image {document.name}] {observation or 'NOT INSPECTED'}"
    elif name.endswith(".pdf") and document.mime_type=="application/pdf":
        text,visual_complete=_pdf_text_and_visual(source,raw,ports)
    else:
        raise InvalidDocument("Unsupported Start-Full source format")
    summary=ports.summarize_complete_text(source,text)
    if not isinstance(summary,str) or not summary.strip():
        raise ValueError("Complete-source synthesis missing")
    return ReadEvidence(source.ref, source.revision,digest,
                        complete=True,visual_complete=visual_complete,
                        summary=summary)
