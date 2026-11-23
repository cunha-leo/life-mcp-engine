"""Google Drive v3 API port for LIFE's authoritative change stream.

This is read-only. The host supplies a properly scoped authenticated Google
Drive client; it must NOT copy OAuth tokens into LIFE documents or logs.
"""
from __future__ import annotations


FIELDS = "id,name,mimeType,parents,version,modifiedTime,trashed,md5Checksum,size,description,webViewLink"
CHANGE_FIELDS = f"nextPageToken,newStartPageToken,changes(fileId,removed,file({FIELDS}))"


class GoogleDriveV3MetadataPort:
    def __init__(self, client):
        self._client=client

    def start_token(self) -> str:
        result=self._client.changes().getStartPageToken(supportsAllDrives=True).execute()
        value=result.get("startPageToken")
        if not value:
            raise ValueError("Missing changes startPageToken")
        return value

    def list_children(self, folder_id: str) -> list[dict]:
        if not folder_id or "'" in folder_id or "\\" in folder_id:
            raise ValueError("Invalid Drive folder ID")
        page=None
        children=[]
        seen_tokens=set()
        while True:
            result=self._client.files().list(
                q=f"'{folder_id}' in parents and trashed=false",
                pageToken=page,pageSize=1000,
                fields=f"nextPageToken,files({FIELDS})",
                supportsAllDrives=True,includeItemsFromAllDrives=True,
            ).execute()
            children.extend(result.get("files",[]))
            page=result.get("nextPageToken")
            if not page:
                break
            if page in seen_tokens:
                raise ValueError("Repeated Google Drive list page token")
            seen_tokens.add(page)
        return children

    def list_changes(self, token: str) -> dict:
        if not token:
            raise ValueError("Missing Drive cursor")
        return self._client.changes().list(
            pageToken=token,pageSize=1000,includeRemoved=True,
            supportsAllDrives=True,includeItemsFromAllDrives=True,
            fields=CHANGE_FIELDS,
        ).execute()
