"""Fail-closed recursive Drive inventory for Start-Full v1.6.

An inventory is metadata provenance, not evidence of reading source contents.
The authenticated host provides a scoped, paginated Google Drive reader.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Protocol

DRIVE_FOLDER_MIME = "application/vnd.google-apps.folder"
EXCLUDED_DIRS = frozenset({"old", "99-historico", "99-histórico", "99-archive"})


@dataclass(frozen=True)
class DriveItem:
    id: str
    name: str
    mime_type: str
    version: str = ""
    modified_time: str = ""
    size: int | None = None

    @property
    def is_folder(self) -> bool:
        return self.mime_type == DRIVE_FOLDER_MIME


@dataclass(frozen=True)
class Inventory:
    root_id: str
    files: tuple[DriveItem, ...]
    folder_ids: tuple[str, ...]
    skipped_folder_ids: tuple[str, ...]
    page_count: int
    metadata_fingerprint: str

    @property
    def is_content_verified(self) -> bool:
        return False


class InventoryPort(Protocol):
    def list_children(self, folder_id: str, page_token: str | None
                      ) -> tuple[tuple[DriveItem, ...], str | None]: ...


def _skip(name: str) -> bool:
    lowered = name.strip().casefold()
    return lowered in EXCLUDED_DIRS or lowered == "99" or lowered.startswith("99-")


def walk(*, port: InventoryPort, root_id: str, max_files: int = 50000,
         max_folders: int = 5000, max_pages: int = 20000) -> Inventory:
    """Enumerate *every page* under a known authorized Drive folder ID.

    Caller must independently authorize root_id. No guessed latest folder,
    no following shortcuts or aliases, and no source material is downloaded.
    """
    if not root_id or not root_id.strip():
        raise ValueError("Canonical root folder ID required")
    if min(max_files,max_folders,max_pages) <= 0:
        raise ValueError("Inventory limits must be positive")

    pending = [root_id]
    visited: set[str] = set()
    all_ids: set[str] = {root_id}
    files: list[DriveItem] = []
    excluded: list[str] = []
    pages = 0

    while pending:
        folder = pending.pop(0)
        if folder in visited:
            raise ValueError("Drive folder cycle or duplicate")
        visited.add(folder)
        if len(visited) > max_folders:
            raise ValueError("Folder limit exceeded; inventory incomplete")
        token: str | None = None
        seen_tokens: set[str] = set()
        while True:
            children, next_token = port.list_children(folder,token)
            pages += 1
            if pages > max_pages:
                raise ValueError("Page limit exceeded; inventory incomplete")
            if not isinstance(children,tuple):
                raise ValueError("Provider must return a complete page tuple")
            for item in children:
                if not item.id or not item.name or not item.mime_type:
                    raise ValueError("Missing Drive metadata")
                if item.id in all_ids:
                    raise ValueError("Duplicate Drive item ID")
                all_ids.add(item.id)
                if item.is_folder:
                    if _skip(item.name):
                        excluded.append(item.id)
                    else:
                        pending.append(item.id)
                else:
                    if item.size is not None and item.size < 0:
                        raise ValueError("Invalid file size")
                    files.append(item)
                    if len(files) > max_files:
                        raise ValueError("File limit exceeded; inventory incomplete")
            if not next_token:
                break
            if next_token == token or next_token in seen_tokens:
                raise ValueError("Drive pagination loop detected")
            seen_tokens.add(next_token)
            token = next_token

    payload = json.dumps({
        "root_id":root_id,
        "files":[vars(f) for f in sorted(files,key=lambda x:x.id)],
        "folders":sorted(visited),
        "skipped":sorted(excluded),
    },sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
    return Inventory(root_id,tuple(sorted(files,key=lambda x:x.id)),
                     tuple(sorted(visited)),tuple(sorted(excluded)),
                     pages,sha256(payload).hexdigest())
