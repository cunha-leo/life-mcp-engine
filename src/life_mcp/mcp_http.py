"""Internal-only Streamable HTTP MCP diagnostics.

Deliberately unauthenticated and READ-ONLY. Never publish a public domain
or host port until protocol-level authentication has been implemented.
"""
from __future__ import annotations

import os

from . import __version__


def build_server():
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError('MCP SDK missing: install with pip install -e ".[mcp]"') from exc

    host = os.getenv("LIFE_HTTP_HOST", "127.0.0.1")
    port = int(os.getenv("LIFE_HTTP_PORT", "8000"))
    mcp = FastMCP("LIFE MCP Engine — diagnostic M1", host=host, port=port,
                  stateless_http=True, json_response=True)

    @mcp.tool()
    def life_health() -> dict[str, str]:
        """M1 diagnostic identity. This is not a production readiness check."""
        return {"status": "M1_DIAGNOSTIC_ONLY", "version": __version__,
                "persistence": "NOT_IMPLEMENTED", "start_full": "DISABLED"}

    @mcp.tool()
    def life_capabilities() -> dict[str, object]:
        """Truthful implemented capabilities; no document reads or writes."""
        return {"diagnostic_tools": ["life_health", "life_capabilities"],
                "project_context": False, "bootstrap": False,
                "document_writes": False, "activity_ledger_persistence": False}
    return mcp


def main() -> None:
    build_server().run(transport="streamable-http")


if __name__ == "__main__":
    main()
