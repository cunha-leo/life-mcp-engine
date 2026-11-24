"""One-time admin-only Drive write/readback/cleanup smoke test.

Creates a clearly-marked ephemeral folder in canonical Progresso, writes a
TEST ONLY file, verifies content and execution binding, and deletes ONLY the
two IDs returned by this run. Never records a Start-Full stage or DB receipt.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import argparse
import os

from .google_drive_runtime_api import GoogleDriveV3, DRIVE_URL
from .start_full_drive_progress import DriveProgress
from .start_full_rclone_token import RcloneOAuthToken
from .workspace_continuity_store import WorkspaceGrant

PROGRESS_ROOT = "1HwirlidRtwMB4NbgM8eCqBmAeSdTRSyj"
START_FULL_PARENT = "1ZQi29vewg5TLDgSDl_2DKQcfnmFBkjRP"


def run_smoke():
    if os.geteuid()!=0:
        raise PermissionError("Admin-only Drive smoke requires root")
    api=GoogleDriveV3(RcloneOAuthToken())
    root=api.get_metadata(PROGRESS_ROOT)
    if (root.get("id")!=PROGRESS_ROOT or root.get("name")!="Progresso"
        or START_FULL_PARENT not in root.get("parents",[])):
        raise PermissionError("Canonical Start-Full progress root mismatch")
    ex="m46-smoke-"+uuid4().hex[:20]
    grant=WorkspaceGrant("operator-ssh-verified","m46-test-agent",
                         frozenset({"core.registry"}),True)
    port=DriveProgress(api,PROGRESS_ROOT,"core.registry",ex,grant,
                       datetime.now(timezone.utc))
    folder_id=None
    file_id=None
    name=None
    props=None
    try:
        folder_id=port.create_or_verify_folder(ex,grant)
        folder=api.get_metadata(folder_id)
        name=folder["name"]
        props=folder["appProperties"]
        data=("M46 SMOKE TEST ONLY. Not Start-Full assimilation; "
              "never count as E1 completed.\n").encode()
        file_id=port.create_checkpoint(folder_id,"PROGRESSO_E1_1.md",data)
        if port.read_checkpoint(folder_id,file_id)!=data:
            raise AssertionError("Drive checkpoint readback mismatch")
        print("M46_GOOGLE_DRIVE_REAL_WRITE_READBACK_VERIFIED")
    finally:
        # Only remove IDs created in THIS invocation, with the original
        # binding intact. Never delete a pre-existing folder.
        if file_id and folder_id and props:
            file_meta=api.get_metadata(file_id)
            if (folder_id in file_meta.get("parents",[])
                and file_meta.get("appProperties")==props
                and file_meta.get("name")=="PROGRESSO_E1_1.md"):
                api._request("DELETE",DRIVE_URL+"/"+api._id(file_id))
                file_id=None
        if folder_id and name and props:
            folder_meta=api.get_metadata(folder_id)
            if (PROGRESS_ROOT in folder_meta.get("parents",[])
                and folder_meta.get("name")==name
                and folder_meta.get("appProperties")==props
                and not api.list_files({
                    "q":f"'{folder_id}' in parents and trashed = false",
                    "fields":"files(id),nextPageToken","pageSize":"1",
                }).get("files")):
                api._request("DELETE",DRIVE_URL+"/"+api._id(folder_id))
                folder_id=None
        if file_id or folder_id:
            raise RuntimeError("Smoke cleanup incomplete; inspect only IDs owned by this run")
    print("M46_SMOKE_ARTIFACTS_REMOVED")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--confirm-smoke-write",action="store_true")
    args=parser.parse_args()
    if not args.confirm_smoke_write:
        parser.error("Explicit operator smoke-write confirmation required")
    run_smoke()


if __name__=="__main__":
    main()
