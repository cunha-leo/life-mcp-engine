"""Verified source reader: text extraction, raw SHA-256 and visual coverage.

The hosting adapter must provide independently authenticated bytes/revisions.
AI summarization and image inspection are explicit injected ports. No text
truncation or metadata-only acceptance is allowed by this reader.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import re
from typing import Protocol
from zipfile import ZipFile, BadZipFile

from .start_full_executor import Source, ReadEvidence
from .workspace_document_worker import extract_docx, extract_markdown, InvalidDocument

MAX_RAW_BYTES = 50 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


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
        visual_complete=not bool(MARKDOWN_IMAGE.search(text))
    elif (name.endswith(".docx") and
          document.mime_type=="application/vnd.openxmlformats-officedocument.wordprocessingml.document"):
        text=extract_docx(raw)
        images=_docx_images(raw)
        for image_name,image_bytes in images:
            observation=ports.inspect_image(source,image_name,image_bytes)
            if not observation or not observation.strip():
                visual_complete=False
    else:
        raise InvalidDocument("Unsupported Start-Full source format")
    summary=ports.summarize_complete_text(source,text)
    if not isinstance(summary,str) or not summary.strip():
        raise ValueError("Complete-source synthesis missing")
    return ReadEvidence(source.ref, source.revision,digest,
                        complete=True,visual_complete=visual_complete,
                        summary=summary)
