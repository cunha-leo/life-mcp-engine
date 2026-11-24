"""Trusted Google Drive v3 API implementation for Start-Full host workers.

The access-token supplier is injected by a root-owned hosting service.
Never accept arbitrary URLs or model-supplied Drive OAuth tokens.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Callable
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from .start_full_source_reader import Downloaded
from .start_full_executor import Source

DRIVE_URL = "https://www.googleapis.com/drive/v3/files"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
FILE_ID = re.compile(r"[A-Za-z0-9_-]{6,256}\Z")
MAX_RESPONSE = 50 * 1024 * 1024
MAX_CHECKPOINT = 1_000_000


@dataclass
class GoogleDriveV3:
    token_supplier: Callable[[],str]
    timeout_seconds: int = 45

    def _id(self, value: str) -> str:
        if not isinstance(value,str) or not FILE_ID.fullmatch(value):
            raise ValueError("Untrusted Drive file id")
        return value

    def _request(self, method: str, base: str, *, params=None,
                 body: bytes | None = None, mime: str | None = None) -> bytes:
        if base != DRIVE_URL and base != UPLOAD_URL and not (
            base.startswith(DRIVE_URL+"/") and
            FILE_ID.fullmatch(base[len(DRIVE_URL)+1:])):
            raise PermissionError("Arbitrary HTTP URL is forbidden")
        token = self.token_supplier()
        if not isinstance(token,str) or len(token)<16 or len(token)>16000:
            raise PermissionError("Verified server-only Google OAuth token missing")
        url = base + ("?"+urlencode(params) if params else "")
        headers={"Authorization":"Bearer "+token,"Accept":"application/json"}
        if mime is not None:
            headers["Content-Type"]=mime
        req=Request(url,data=body,headers=headers,method=method)
        try:
            with urlopen(req,timeout=self.timeout_seconds) as resp:
                data=resp.read(MAX_RESPONSE+1)
        except HTTPError as exc:
            raise RuntimeError(f"Google Drive API error {exc.code}") from None
        if len(data)>MAX_RESPONSE:
            raise ValueError("Drive response exceeds bounded read")
        return data

    def _json(self,method: str,base: str,*,params=None,
              payload=None) -> dict:
        body=None if payload is None else json.dumps(payload,separators=(",",":")).encode()
        response=json.loads(self._request(method,base,params=params,
                                         body=body,mime="application/json" if body else None))
        if not isinstance(response,dict):
            raise ValueError("Drive JSON response must be an object")
        return response

    def list_files(self, query: dict[str,str]) -> dict:
        allowed={"spaces","q","pageSize","fields","pageToken",
                 "supportsAllDrives","includeItemsFromAllDrives"}
        if not set(query).issubset(allowed):
            raise ValueError("Unapproved Drive list query")
        if len(query.get("q",""))>1000:
            raise ValueError("Drive filter too long")
        return self._json("GET",DRIVE_URL,params=query)

    def get_metadata(self,file_id: str) -> dict:
        return self._json("GET",DRIVE_URL+"/"+self._id(file_id),
                          params={"fields":"id,name,mimeType,parents,appProperties,version,size,modifiedTime",
                                  "supportsAllDrives":"true"})

    def find_child_by_name(self,parent_id: str,name: str) -> list[dict]:
        parent_id=self._id(parent_id)
        if not isinstance(name,str) or not 1<=len(name)<=180 or any(x in name for x in ("\x00","\n","\r")):
            raise ValueError("Untrusted Drive child name")
        escaped=name.replace("\\","\\\\").replace("'","\\'")
        query={
            "q":f"'{parent_id}' in parents and name = '{escaped}' and trashed = false",
            "spaces":"drive","fields":"nextPageToken,files(id,name,mimeType,parents,appProperties)",
            "pageSize":"1000","supportsAllDrives":"true",
            "includeItemsFromAllDrives":"true",
        }
        output=[]
        seen=set()
        while True:
            result=self.list_files(query)
            items=result.get("files")
            if not isinstance(items,list):
                raise ValueError("Malformed Drive search response")
            output.extend(items)
            token=result.get("nextPageToken")
            if not token:
                break
            if token in seen or len(seen)>100:
                raise ValueError("Drive pagination loop")
            seen.add(token)
            query["pageToken"]=token
        return output

    def create_folder(self,parent_id: str,name: str,
                      properties: dict[str,str]) -> dict:
        return self._json("POST",DRIVE_URL,params={"fields":"id"},
                          payload={"name":name,"mimeType":"application/vnd.google-apps.folder",
                                   "parents":[self._id(parent_id)],"appProperties":properties})

    def create_text_file(self,parent_id: str,name: str,content: bytes,
                         properties: dict[str,str]) -> dict:
        if not isinstance(content,bytes) or not 0<len(content)<=MAX_CHECKPOINT:
            raise ValueError("Invalid checkpoint bytes")
        metadata={"name":name,"mimeType":"text/markdown",
                  "parents":[self._id(parent_id)],"appProperties":properties}
        boundary="life-startfull-checkpoint-boundary"
        header=json.dumps(metadata,separators=(",",":")).encode()
        body=(b"--"+boundary.encode()+b"\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
              +header+b"\r\n--"+boundary.encode()
              +b"\r\nContent-Type: text/markdown; charset=UTF-8\r\n\r\n"
              +content+b"\r\n--"+boundary.encode()+b"--\r\n")
        result=self._request("POST",UPLOAD_URL,params={"uploadType":"multipart","fields":"id"},
                             body=body,mime="multipart/related; boundary="+boundary)
        value=json.loads(result)
        if not isinstance(value,dict) or not value.get("id"):
            raise ValueError("Drive upload response missing ID")
        return value

    def download_bytes(self,file_id: str) -> bytes:
        ident=self._id(file_id)
        metadata=self.get_metadata(ident)
        if metadata.get("mimeType","").startswith("application/vnd.google-apps."):
            raise ValueError("Native Google files require an approved export policy")
        return self._request("GET",DRIVE_URL+"/"+ident,
                             params={"alt":"media","supportsAllDrives":"true"})

    def download_by_id(self,file_id: str) -> bytes:
        return self.download_bytes(file_id)

    def current_revision(self,file_id: str) -> str:
        version=self.get_metadata(file_id).get("version")
        if version is None or not str(version):
            raise ValueError("Drive source revision missing")
        return str(version)

    def download(self,source: Source) -> Downloaded:
        if not source.ref.startswith("drive:"):
            raise ValueError("Google Drive reader accepts Drive sources only")
        ident=self._id(source.ref[6:])
        meta=self.get_metadata(ident)
        return Downloaded(name=meta["name"],mime_type=meta["mimeType"],
                          version=str(meta.get("version") or ""),
                          data=self.download_bytes(ident))
