"""Google Drive v3 metadata adapter for the canonical Start-Full inventory.

The authenticated host injects the HTTP client and OAuth token; this module
does not handle OAuth, expose API credentials, or cross workspace grants.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
import re

from .start_full_inventory import DriveItem

DRIVE_ID = re.compile(r"[A-Za-z0-9_-]{6,256}\Z")


@dataclass(frozen=True)
class GoogleDriveInventoryPort:
    """Provider implements GET /drive/v3/files with the supplied query.

    It must raise on HTTP failures; never return a partial success response.
    """
    list_files: Callable[[dict[str, str]], dict]

    def list_children(self, folder_id: str, page_token: str | None
                      ) -> tuple[tuple[DriveItem,...],str | None]:
        if not DRIVE_ID.fullmatch(folder_id):
            raise ValueError("Invalid trusted folder ID")
        if page_token is not None and (not page_token or len(page_token)>4096):
            raise ValueError("Invalid page token")
        query={
            "spaces":"drive",
            "q":f"'{folder_id}' in parents and trashed = false",
            "pageSize":"1000",
            "fields":"nextPageToken,files(id,name,mimeType,version,modifiedTime,size)",
            "supportsAllDrives":"true",
            "includeItemsFromAllDrives":"true",
        }
        if page_token:
            query["pageToken"]=page_token
        response=self.list_files(query)
        if not isinstance(response,dict) or not isinstance(response.get("files"),list):
            raise ValueError("Invalid Google Drive page response")
        output=[]
        for f in response["files"]:
            if not isinstance(f,dict):
                raise ValueError("Malformed Drive file")
            ident=f.get("id")
            if not isinstance(ident,str) or not DRIVE_ID.fullmatch(ident):
                raise ValueError("Drive file ID missing or invalid")
            if not isinstance(f.get("name"),str) or not isinstance(f.get("mimeType"),str):
                raise ValueError("Drive file metadata incomplete")
            raw_size=f.get("size")
            size=None
            if raw_size is not None:
                try:
                    size=int(raw_size)
                except (TypeError,ValueError) as exc:
                    raise ValueError("Invalid Drive file size") from exc
                if size<0:
                    raise ValueError("Invalid Drive file size")
            output.append(DriveItem(id=ident,name=f["name"],
                mime_type=f["mimeType"],version=str(f.get("version") or ""),
                modified_time=str(f.get("modifiedTime") or ""),size=size))
        token=response.get("nextPageToken")
        if token is not None and (not isinstance(token,str) or not token):
            raise ValueError("Invalid Drive nextPageToken")
        return tuple(output),token
