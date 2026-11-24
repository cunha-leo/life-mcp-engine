"""Non-destructive authenticated Drive readback smoke test (VPS host only)."""
from __future__ import annotations

import argparse
from hashlib import sha256

from .google_drive_runtime_api import GoogleDriveV3
from .start_full_rclone_token import RcloneOAuthToken


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--file-id",required=True)
    p.add_argument("--sha256",required=True)
    p.add_argument("--rclone-config",default="/root/.config/rclone/rclone.conf")
    args=p.parse_args()
    if len(args.sha256)!=64 or any(c not in "0123456789abcdef" for c in args.sha256):
        raise ValueError("Expected immutable SHA256 required")
    api=GoogleDriveV3(RcloneOAuthToken(config_path=args.rclone_config))
    meta=api.get_metadata(args.file_id)
    if meta.get("id")!=args.file_id:
        raise ValueError("Drive metadata ID mismatch")
    content=api.download_bytes(args.file_id)
    actual=sha256(content).hexdigest()
    if actual!=args.sha256:
        raise ValueError("Drive content SHA256 changed")
    print("LIFE_DRIVE_AUTHENTICATED_READBACK_VERIFIED")
    print("sha256="+actual)
    print("source_revision="+str(meta.get("version") or "UNKNOWN"))


if __name__=="__main__":
    main()
