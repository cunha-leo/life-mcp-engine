"""Safely verify M2.1 runtime connectivity without exposing database credentials.

Usage (inside a trusted service network, with LIFE_DATABASE_URL injected by
secret manager): python -m life_mcp.db_smoke

READ-ONLY. No writes, no MCP tools, no secrets in output.
"""
from __future__ import annotations
import json
import sys
from .persistence import LifeStore, PersistenceUnavailable


def main() -> int:
    try:
        status = LifeStore().status()
        if status.current_user != "life_mcp_app":
            print(json.dumps({"status": "FAILED", "reason": "unexpected_database_role"}))
            return 2
        print(json.dumps({
            "status": "CONNECTED_READ_ONLY",
            "database": status.database,
            "role": status.current_user,
            "migration": status.migration,
            "project_count": status.project_count,
        }))
        return 0
    except (PersistenceUnavailable, OSError, ValueError) as exc:
        print(json.dumps({"status": "FAILED", "error_type": type(exc).__name__}))
        return 1
    except Exception as exc:
        print(json.dumps({"status": "FAILED", "error_type": type(exc).__name__}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
