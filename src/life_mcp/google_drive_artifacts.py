"""Google Drive artifact adapter using an injected authenticated Drive v3 client.

The client is supplied by each provider's gateway with narrowly scoped OAuth
permissions. The LIFE core never receives or stores OAuth refresh tokens.
Files are uploaded only to an explicitly approved folder ID; no implicit
folder creation, provider code changes or public sharing.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from typing import Protocol


class DriveV3Client(Protocol):
    def files(self): ...


class GoogleDriveArtifactPort:
    def __init__(self, drive_client: DriveV3Client):
        self._drive = drive_client

    def upload(self, *, parent_drive_id: str, filename: str, contents: bytes,
               mime_type: str, idempotency_key: str) -> tuple[str, str]:
        """Upload via injected Drive v3 API and return stable ID + version.

        Idempotency is handled by the trusted host before upload; callers must
        not retry blindly after an uncertain network failure.
        """
        if not all((parent_drive_id, filename, mime_type, idempotency_key)):
            raise ValueError("Missing upload fields")
        if not contents:
            raise ValueError("Cannot upload empty file")
        from googleapiclient.http import MediaIoBaseUpload
        media=MediaIoBaseUpload(BytesIO(contents),mimetype=mime_type,resumable=False)
        metadata={"name":filename,"parents":[parent_drive_id],
                  "appProperties":{"life_artifact_key":idempotency_key,
                                   "life_sha256":sha256(contents).hexdigest()}}
        result=(self._drive.files().create(
            body=metadata,media_body=media,
            fields="id,version,parents,appProperties",
            supportsAllDrives=True).execute())
        if result.get("parents") != [parent_drive_id]:
            raise ValueError("Drive returned unexpected parent folder")
        if result.get("appProperties",{}).get("life_artifact_key")!=idempotency_key:
            raise ValueError("Drive returned unexpected artifact identity")
        return result["id"],str(result["version"])

    def read_file(self, drive_file_id: str) -> bytes:
        """Raw binary bytes from stored file, not Google-native Docs export."""
        if not drive_file_id:
            raise ValueError("Missing file ID")
        response=self._drive.files().get_media(fileId=drive_file_id,
                                               supportsAllDrives=True).execute()
        if not isinstance(response,bytes):
            raise ValueError("Drive returned non-binary content")
        return response

    def list_folder(self, folder_id: str) -> list[dict]:
        """Live, paginated directory listing by ID. No path string guessing."""
        if not folder_id:
            raise ValueError("Missing folder ID")
        found=[]
        page=None
        while True:
            r=(self._drive.files().list(
                q=f"'{folder_id}' in parents and trashed = false",
                fields="nextPageToken,files(id,name,mimeType,version,parents,modifiedTime)",
                pageSize=1000,pageToken=page,
                supportsAllDrives=True,includeItemsFromAllDrives=True).execute())
            found.extend(r.get("files",[]))
            page=r.get("nextPageToken")
            if not page:
                break
        return found
