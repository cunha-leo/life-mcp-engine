"""Artifact ingest and retrieval orchestration; no provider credentials inside LIFE.

The host adapter captures files with consent and provides the canonical Drive
folder and authenticated provider. Registry writes happen only after Drive
readback; failed readbacks cannot produce VALIDATED entries.
"""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol

from .artifact_catalog import ArtifactRecord, ArtifactCatalog, BinaryArtifactSource, retrieve_artifact


class DriveWritePort(BinaryArtifactSource, Protocol):
    def upload(self, *, parent_drive_id: str, filename: str, contents: bytes,
               mime_type: str, idempotency_key: str) -> tuple[str, str]: ...
    def list_folder(self, folder_id: str) -> list[dict]: ...


@dataclass(frozen=True)
class UploadRequest:
    artifact_id: str
    workspace_id: str
    folder_id: str
    filename: str
    mime_type: str
    contents: bytes
    kind: str
    title: str
    session_id: str
    adapter_id: str
    module: str = ""
    lesson: str = ""
    subject: str = ""
    tags: tuple[str, ...] = ()
    source_refs: tuple[str, ...] = ()


def store_artifact(*, request: UploadRequest, catalog: ArtifactCatalog,
                   drive: DriveWritePort, authorized_workspaces: frozenset[str],
                   authorized_folders: frozenset[str]) -> ArtifactRecord:
    if request.workspace_id not in authorized_workspaces:
        raise PermissionError("Workspace is outside grant")
    if request.folder_id not in authorized_folders:
        raise PermissionError("Destination folder not authorized")
    if not request.contents:
        raise ValueError("Empty content")
    if not request.filename or "/" in request.filename or "\\" in request.filename:
        raise ValueError("Unsafe filename")
    if not request.mime_type:
        raise ValueError("MIME type required")
    file_id, revision = drive.upload(
        parent_drive_id=request.folder_id,
        filename=request.filename, contents=request.contents,
        mime_type=request.mime_type, idempotency_key=request.artifact_id)
    if not file_id or not revision:
        raise ValueError("Drive did not confirm file identity and revision")
    digest = sha256(request.contents).hexdigest()
    # Verify exact persisted bytes before registering artifact as recoverable.
    if sha256(drive.read_file(file_id)).hexdigest() != digest:
        raise ValueError("Drive readback integrity failure")
    row = ArtifactRecord(
        artifact_id=request.artifact_id, workspace_id=request.workspace_id,
        drive_file_id=file_id, parent_drive_id=request.folder_id,
        kind=request.kind, title=request.title, sha256=digest,
        revision=revision, session_id=request.session_id,
        adapter_id=request.adapter_id, module=request.module,
        lesson=request.lesson, subject=request.subject,
        tags=request.tags, source_refs=request.source_refs)
    catalog.register(row, authorized_workspaces=authorized_workspaces)
    return row


def course_structure(*, drive: DriveWritePort, folder_id: str,
                     authorized_folders: frozenset[str]) -> list[dict]:
    if folder_id not in authorized_folders:
        raise PermissionError("Folder outside grant")
    # This is a LIVE directory read; never substitute a stale registry listing.
    return drive.list_folder(folder_id)
