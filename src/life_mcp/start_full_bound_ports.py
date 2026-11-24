"""Bind a trusted manifest and authenticated reading/checkpoint providers.

This is an internal adapter. The host, NOT the model message, must establish
WorkspaceGrant, Google Drive OAuth and the authorized execution identity.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .start_full_executor import Source, ReadEvidence, fingerprint
from .start_full_source_reader import ContentPorts, read_verified
from .start_full_drive_progress import DriveProgress
from .workspace_continuity_store import WorkspaceGrant


@dataclass
class BoundStartFullPorts:
    grant: WorkspaceGrant
    manifest_reader: Callable[[WorkspaceGrant], tuple[Source,...]]
    source_reader: ContentPorts
    progress: DriveProgress

    def _authorize(self, grant: WorkspaceGrant) -> None:
        if (not self.grant.actor_id or
            (grant.actor_id,grant.adapter_id,grant.allowed_workspaces)
                != (self.grant.actor_id,self.grant.adapter_id,
                    self.grant.allowed_workspaces)):
            raise PermissionError("Untrusted Start-Full host identity")

    def manifest(self, grant: WorkspaceGrant) -> tuple[Source,...]:
        self._authorize(grant)
        items=self.manifest_reader(grant)
        if not isinstance(items,tuple):
            raise ValueError("Trusted manifest must be a complete tuple")
        for item in items:
            grant.require(item.workspace)
        fingerprint(items)
        return items

    def read(self, source: Source) -> ReadEvidence:
        self.grant.require(source.workspace)
        return read_verified(source=source,ports=self.source_reader)

    def create_or_verify_folder(self, execution_id: str,
                                grant: WorkspaceGrant) -> str:
        self._authorize(grant)
        return self.progress.create_or_verify_folder(execution_id,grant)

    def create_checkpoint(self,folder: str,name: str,content: bytes) -> str:
        self.grant.require(self.progress.workspace_key,write=True)
        return self.progress.create_checkpoint(folder,name,content)

    def read_checkpoint(self,folder: str,ref: str) -> bytes:
        return self.progress.read_checkpoint(folder,ref)
