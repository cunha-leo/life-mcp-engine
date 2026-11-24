"""Drive-backed Start-Full checkpoint storage boundary.

Host must inject an authenticated, authorized Drive API implementation and
serialize writes for a single execution. No OAuth token/secret is processed here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re
from typing import Protocol

from .workspace_continuity_store import WorkspaceGrant
from .start_full_inventory import DRIVE_FOLDER_MIME

CHECKPOINT_NAME = re.compile(r"PROGRESSO_E(?:[1-9]|1[0-2])_[1-9][0-9]*[.]md\Z")
MAX_CHECKPOINT_BYTES = 1_000_000


class DriveProgressApi(Protocol):
    def get_metadata(self, file_id: str) -> dict: ...
    def create_folder(self, parent_id: str, name: str, properties: dict[str,str]) -> dict: ...
    def find_child_by_name(self, parent_id: str, name: str) -> list[dict]: ...
    def create_text_file(self, parent_id: str, name: str, content: bytes,
                         properties: dict[str,str]) -> dict: ...
    def download_bytes(self, file_id: str) -> bytes: ...


@dataclass
class DriveProgress:
    api: DriveProgressApi
    progress_root_id: str
    workspace_key: str
    execution_id: str
    grant: WorkspaceGrant
    started_at: datetime
    existing_folder_id: str | None = None
    folder_id: str | None = field(default=None, init=False)

    def _properties(self) -> dict[str,str]:
        return {"life_execution_id":self.execution_id,
                "life_adapter_id":self.grant.adapter_id,
                "life_workspace":self.workspace_key}

    def _validate(self, metadata: dict, *, file_id: str, parent: str,
                  folder: bool, name: str | None = None) -> None:
        if metadata.get("id") != file_id or parent not in metadata.get("parents",()):
            raise PermissionError("Drive item outside authorized execution folder")
        if (metadata.get("mimeType") == DRIVE_FOLDER_MIME) != folder:
            raise ValueError("Unexpected Drive item type")
        if name is not None and metadata.get("name") != name:
            raise ValueError("Drive item name mismatch")
        if metadata.get("appProperties") != self._properties():
            raise PermissionError("Drive execution binding invalid")

    def create_or_verify_folder(self, execution_id: str, grant: WorkspaceGrant) -> str:
        grant.require(self.workspace_key, write=True)
        if (execution_id != self.execution_id or
                grant.actor_id != self.grant.actor_id or
                grant.adapter_id != self.grant.adapter_id):
            raise PermissionError("Execution identity mismatch")
        root = self.api.get_metadata(self.progress_root_id)
        if root.get("id") != self.progress_root_id or root.get("mimeType") != DRIVE_FOLDER_MIME:
            raise ValueError("Start-Full canonical progress root not verified")
        if self.existing_folder_id:
            info = self.api.get_metadata(self.existing_folder_id)
            self._validate(info,file_id=self.existing_folder_id,
                           parent=self.progress_root_id,folder=True)
            self.folder_id = self.existing_folder_id
            return self.folder_id
        if self.folder_id:
            return self.folder_id
        when = self.started_at.strftime("%Y-%m-%d_%H%M")
        adapter = re.sub(r"[^A-Za-z0-9_-]", "-",self.grant.adapter_id)[:32]
        if not adapter or not self.execution_id.strip():
            raise ValueError("Trusted execution identity required")
        name = f"{adapter}_{when}"
        # Never use an existing folder by name, even if it looks like our latest.
        if self.api.find_child_by_name(self.progress_root_id,name):
            raise ValueError("Start-Full folder name collision: trusted ID required")
        created = self.api.create_folder(self.progress_root_id,name,self._properties())
        file_id = created.get("id")
        if not isinstance(file_id,str) or len(file_id)<8:
            raise ValueError("Drive folder create did not return a valid ID")
        self._validate(self.api.get_metadata(file_id),file_id=file_id,
                       parent=self.progress_root_id,folder=True,name=name)
        self.folder_id = file_id
        return file_id

    def create_checkpoint(self, folder: str, name: str, content: bytes) -> str:
        self.grant.require(self.workspace_key,write=True)
        if not self.folder_id or folder != self.folder_id:
            raise PermissionError("Checkpoint folder not bound")
        if not CHECKPOINT_NAME.fullmatch(name):
            raise ValueError("Invalid immutable checkpoint name")
        if not isinstance(content,bytes) or not 0<len(content)<=MAX_CHECKPOINT_BYTES:
            raise ValueError("Invalid checkpoint byte length")
        existing=self.api.find_child_by_name(folder,name)
        if existing:
            # Recover only our own byte-identical orphan after a DB write error.
            # Never replace a checkpoint or accept an unknown previous author.
            if len(existing) != 1:
                raise ValueError("Ambiguous immutable checkpoint name")
            ident=existing[0].get("id")
            if not isinstance(ident,str) or len(ident)<8:
                raise ValueError("Existing checkpoint ID is invalid")
            self._validate(self.api.get_metadata(ident),file_id=ident,
                           parent=folder,folder=False,name=name)
            if self.read_checkpoint(folder,ident) != content:
                raise ValueError("Immutable checkpoint content conflict")
            return ident
        created=self.api.create_text_file(folder,name,content,self._properties())
        ident=created.get("id")
        if not isinstance(ident,str) or len(ident)<8:
            raise ValueError("Drive checkpoint create did not return an ID")
        self._validate(self.api.get_metadata(ident),file_id=ident,
                       parent=folder,folder=False,name=name)
        return ident

    def read_checkpoint(self, folder: str, ref: str) -> bytes:
        self.grant.require(self.workspace_key)
        if not self.folder_id or folder != self.folder_id:
            raise PermissionError("Readback must belong to own execution")
        meta=self.api.get_metadata(ref)
        self._validate(meta,file_id=ref,parent=folder,folder=False)
        if not CHECKPOINT_NAME.fullmatch(meta.get("name","")):
            raise ValueError("Unexpected checkpoint name")
        content=self.api.download_bytes(ref)
        if not isinstance(content,bytes) or len(content)>MAX_CHECKPOINT_BYTES:
            raise ValueError("Untrusted checkpoint content")
        return content
