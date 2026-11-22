# M1 — Foundation checkpoint

**Date:** 2026-11-22  
**Source:** R6 blueprint, approved MVP.  
**Status:** First executable foundation committed, tests passed. This is **NOT** an operational LIFE MCP.

## Verified implementation

- Private GitHub repository: https://github.com/cunha-leo/life-mcp-engine
- Clone: `C:\Dev\life-mcp-engine`
- Branch: `main`
- Initial implementation commit: `b695f1e`
- Python typed contracts: project profile/status, activity event, runtime identity.
- Permission Guard: exact allowlist, explicit deny list, project mismatch blocked. Writes and Start-Full disabled in M1.
- State machine: `UNKNOWN != NEW`, revision increment, verified completion requires bootstrap execution ID.
- Selective source routing: reference selection only, without reading real files.
- Diagnostic MCP tool entrypoint: `life_health`, `life_capabilities`, requires optional installation of SDK.
- Unit tests: **11 passed, 0 failures**, via `py -m unittest discover -s C:\Dev\life-mcp-engine\tests -v` on Windows device `cunha`.
- GitHub repository verified **private**, local branch tracking `origin/main`, clean after initial push.

## Not yet implemented or tested

- MCP diagnostic server runtime has **not** been installed/launched/tested; only its module is written.
- No PostgreSQL `life_mcp_db`, migrations, durable state, Activity Ledger store or checkpoint persistence.
- No canonical Drive reading, Start-Full E1–E11, Launchpad, writeable stewardship, console, n8n integration, EasyPanel deployment or public DNS.
- No live tests in ChatGPT/Work/Codex as MCP clients.
- Existing LIFE canonical Start-Full authorization protocol remains unchanged.

## Next action: M1 refinement, then M2

1. Ratify contract fields against R3/R4/R6 schema; add validation scenarios.
2. Validate optional official MCP SDK installation and run diagnostic tools locally, using stdio.
3. Inspect existing PostgreSQL (roles/network/backups), then create isolated `life_mcp_db` for M2.
4. Introduce durable storage with schema migrations, optimistic revisions and Ledger idempotency.
5. Capture verified Git SHA and create R7 recovery package as a full copy of R6 plus this checkpoint.
