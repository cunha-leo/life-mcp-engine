"""Root-only rclone OAuth token adapter for trusted LIFE workers.

Reads rclone's configured token in memory. Never logs or returns it to chat,
n8n or MCP. The host must own the config and restrict file permissions.
"""
from __future__ import annotations

from configparser import ConfigParser
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import subprocess


class RcloneOAuthToken:
    def __init__(self, *, config_path: str = "/root/.config/rclone/rclone.conf",
                 remote: str = "upexnote-drive"):
        self._path=Path(config_path)
        self._remote=remote

    def _read(self) -> dict:
        mode=self._path.stat().st_mode & 0o777
        if mode & 0o077:
            raise PermissionError("rclone token config must be owner-only")
        config=ConfigParser(interpolation=None)
        if not config.read(self._path):
            raise RuntimeError("rclone config not readable")
        if not config.has_section(self._remote):
            raise ValueError("Trusted rclone Drive remote missing")
        if config.get(self._remote,"type",fallback="")!="drive":
            raise ValueError("Untrusted rclone remote type")
        raw=config.get(self._remote,"token",fallback="")
        try:
            token=json.loads(raw)
        except ValueError as exc:
            raise RuntimeError("Invalid stored OAuth token") from exc
        if not isinstance(token,dict) or not isinstance(token.get("access_token"),str):
            raise RuntimeError("OAuth access token unavailable")
        return token

    def __call__(self) -> str:
        token=self._read()
        expiry=token.get("expiry")
        if not isinstance(expiry,str):
            raise PermissionError("OAuth token expiry not verifiable")
        until=datetime.fromisoformat(expiry.replace("Z","+00:00"))
        if until.tzinfo is None:
            raise PermissionError("Untrusted OAuth expiry")
        if until <= datetime.now(timezone.utc)+timedelta(minutes=5):
            # Force rclone's built-in credential refresh without revealing
            # its stdout/stderr or any OAuth material to the assistant.
            subprocess.run(["rclone","about",self._remote+":"],check=True,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           timeout=60)
            token=self._read()
            until=datetime.fromisoformat(str(token.get("expiry","")).replace("Z","+00:00"))
            if until <= datetime.now(timezone.utc)+timedelta(seconds=30):
                raise PermissionError("Google OAuth refresh did not renew token")
        value=token["access_token"]
        if not 16<=len(value)<=16000:
            raise PermissionError("Invalid OAuth access token length")
        return value
