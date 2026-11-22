"""Read-only MCP diagnostic adapter for M1; not connected to LIFE data."""
from . import __version__


def main() -> None:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise SystemExit('Install MCP extra first: py -m pip install -e ".[mcp]"') from exc

    mcp = FastMCP("LIFE MCP Engine — M1 diagnostic")

    @mcp.tool()
    def life_health() -> dict[str, str]:
        """Report diagnostic process status only; NOT a readiness claim."""
        return {"status": "M1_DIAGNOSTIC_ONLY", "version": __version__,
                "persistence": "NOT_IMPLEMENTED", "start_full": "DISABLED"}

    @mcp.tool()
    def life_capabilities() -> dict[str, object]:
        """List capabilities actually available at M1."""
        return {"read_only_diagnostics": ["life_health", "life_capabilities"],
                "project_context": False, "bootstrap": False, "document_writes": False,
                "activity_ledger_persistence": False}

    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
