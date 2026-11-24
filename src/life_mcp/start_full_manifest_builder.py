"""Build a content-hashed E1–E12 manifest from verified Drive inventories.

This deliberately does not derive scope from chat input or registry filenames.
A trusted host must pin every StageRoot (folder id, stage, workspace grant),
supply a Drive API port, and independently classify non-Drive E12 sources.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol

from .start_full_executor import Source, fingerprint
from .start_full_inventory import InventoryPort, walk
from .workspace_continuity_store import WorkspaceGrant

MAX_SOURCE_BYTES = 50 * 1024 * 1024
SUPPORTED = (".md", ".docx", ".pdf", ".png", ".jpg", ".jpeg", ".webp")


@dataclass(frozen=True)
class StageRoot:
    stage: int
    folder_id: str
    workspace_key: str


class FileEvidencePort(Protocol):
    def download_by_id(self, file_id: str) -> bytes: ...
    def current_revision(self, file_id: str) -> str: ...


def build_manifest(*, roots: tuple[StageRoot,...], 
                   authorized_roots: frozenset[StageRoot],
                   grant: WorkspaceGrant, inventory: InventoryPort,
                   files: FileEvidencePort,
                   additional_sources: tuple[Source,...] = ()) -> tuple[Source,...]:
    if (not roots or len(set(roots)) != len(roots) or
            not all(isinstance(r,StageRoot) and 1<=r.stage<=12 for r in roots)):
        raise ValueError("Invalid or duplicate stage roots")
    if not set(roots).issubset(authorized_roots):
        raise PermissionError("Unapproved canonical stage root")
    manifest=[]
    for root in sorted(roots,key=lambda r:(r.stage,r.folder_id)):
        grant.require(root.workspace_key)
        result=walk(port=inventory,root_id=root.folder_id)
        if not result.files:
            raise ValueError(f"No files in required stage {root.stage}")
        for item in result.files:
            if not item.name.lower().endswith(SUPPORTED):
                raise ValueError(f"Unsupported or unclassified source: {item.id}")
            if not item.version:
                raise ValueError("Drive revision is missing: "+item.id)
            before=files.current_revision(item.id)
            if before!=item.version:
                raise ValueError("Source changed after inventory: "+item.id)
            raw=files.download_by_id(item.id)
            if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_SOURCE_BYTES:
                raise ValueError("Source missing or beyond safety limit: "+item.id)
            after=files.current_revision(item.id)
            if after!=before:
                raise ValueError("Source changed during snapshot: "+item.id)
            manifest.append(Source(root.stage,root.workspace_key,
                                   "drive:"+item.id,before,sha256(raw).hexdigest()))
    for src in additional_sources:
        grant.require(src.workspace)
        manifest.append(src)
    result=tuple(manifest)
    fingerprint(result)  # Requires at least one actual source for all 12 stages
    return result
