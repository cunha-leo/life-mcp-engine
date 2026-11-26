"""Internal-only Streamable HTTP MCP diagnostics.

The application is read-only and does not authenticate requests itself.
Any browser-facing proxy must enforce authorization on every path.
"""
from __future__ import annotations

import os

from . import __version__
from .mcp_surface import launchpad, protocol, readiness


HOME_PAGE = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LIFE MCP Engine</title>
<style>
:root{color-scheme:dark;font:16px/1.5 system-ui,sans-serif;background:#101822;color:#edf2f7}
body{margin:0;padding:clamp(1.25rem,6vw,4rem)}
main{max-width:44rem;margin:0 auto;padding:clamp(1.25rem,5vw,3rem);background:#162230;border:1px solid #304154;border-radius:1rem}
h1{margin:0;font-size:clamp(2rem,7vw,3.5rem);line-height:1.1}
p{color:#b9c8d8;margin:.75rem 0}
h2{margin:2rem 0 .5rem;font-size:1.15rem}
dl{margin:0}dl div{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.25rem 1rem;padding:.65rem 0;border-bottom:1px solid #304154}
dd{margin:0;color:#b9c8d8}.ready{color:#9bddc8}
</style>
</head>
<body>
<main>
<h1>LIFE MCP Engine</h1>
<p lang="en">Context &amp; Continuity Infrastructure</p>
<p><strong>Ambiente</strong> · Development / Foundation<br>
<strong>Estado</strong> · Infraestrutura inicial operacional</p>
<h2>Componentes</h2>
<dl>
<div><dt>MCP Server</dt><dd class="ready">Online</dd></div>
<div><dt>PostgreSQL</dt><dd class="ready">Provisionado</dd></div>
<div><dt>Context Engine</dt><dd>Em desenvolvimento</dd></div>
<div><dt>Activity Ledger</dt><dd>Planejado</dd></div>
<div><dt>Admin Console</dt><dd>Em desenvolvimento</dd></div>
</dl>
</main>
</body>
</html>
"""


def build_server():
    try:
        from mcp.server.fastmcp import FastMCP
        from starlette.responses import HTMLResponse
    except ImportError as exc:
        raise RuntimeError('MCP SDK missing: install with pip install -e ".[mcp]"') from exc

    host = os.getenv("LIFE_HTTP_HOST", "127.0.0.1")
    port = int(os.getenv("LIFE_HTTP_PORT", "8000"))
    oauth_vars = ("LIFE_OAUTH_ISSUER", "LIFE_OAUTH_JWKS_URI",
                  "LIFE_OAUTH_RESOURCE", "LIFE_OAUTH_ALLOWED_CLIENTS")
    configured = [bool(os.getenv(key)) for key in oauth_vars]
    if any(configured) and not all(configured):
        raise RuntimeError("Incomplete OAuth resource-server configuration")
    oauth_enabled = all(configured)
    options = {}
    if oauth_enabled:
        from .mcp_oauth import OAuthResourceConfig, JWTAccessVerifier
        from mcp.server.auth.settings import AuthSettings
        from pydantic import AnyHttpUrl
        config = OAuthResourceConfig(
            issuer=os.environ["LIFE_OAUTH_ISSUER"],
            jwks_uri=os.environ["LIFE_OAUTH_JWKS_URI"],
            audience=os.environ["LIFE_OAUTH_RESOURCE"],
            required_scopes=frozenset({"openid"}),
            allowed_clients=frozenset(os.environ["LIFE_OAUTH_ALLOWED_CLIENTS"].split()),
        )
        if not config.allowed_clients:
            raise RuntimeError("OAuth allowed client list is empty")
        options = {
            "token_verifier": JWTAccessVerifier(config),
            "auth": AuthSettings(
                issuer_url=AnyHttpUrl(config.issuer),
                resource_server_url=AnyHttpUrl(config.audience),
                required_scopes=sorted(config.required_scopes),
                validate_token_resource=True,
            ),
        }
    mcp = FastMCP("LIFE MCP Engine — Context Gateway M4.1",
                  host=host,port=port,stateless_http=True,json_response=True,
                  **options)

    if oauth_enabled:
        # MCP's default Pydantic URL serialization may append '/' to the
        # issuer root. ChatGPT requires exact OAuth issuer equality (RFC9207).
        from starlette.responses import JSONResponse

        @mcp.custom_route("/.well-known/oauth-protected-resource/mcp",
                          methods=["GET", "HEAD"],include_in_schema=False)
        async def canonical_protected_resource(_request):
            return JSONResponse({
                "resource":config.audience,
                "authorization_servers":[config.issuer],
                "scopes_supported":sorted(config.required_scopes),
            },headers={"Cache-Control":"no-store"})

    @mcp.custom_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def home(_request):
        return HTMLResponse(HOME_PAGE, headers={"Cache-Control": "no-store"})

    @mcp.tool()
    def life_health() -> dict[str, str]:
        """M1 diagnostic identity. This is not a production readiness check."""
        return {"status": "M4.1_OAUTH_GATEWAY" if oauth_enabled
                else "M1_DIAGNOSTIC_ONLY", "version": __version__,
                "persistence": "SCOPED_POSTGRES_READ_CONFIGURED" if oauth_enabled
                else "NOT_IMPLEMENTED",
                "start_full": "V1.6_PROTOCOL_NO_EXECUTOR" if oauth_enabled
                else "DISABLED"}

    @mcp.tool()
    def life_capabilities() -> dict[str, object]:
        """Truthful implemented capabilities; no document reads or writes."""
        return {"diagnostic_tools": ["life_health", "life_capabilities"],
                "authenticated_context_tools": ["life_login","life_areas",
                    "life_continue","life_find_context","life_start_full_state"] if oauth_enabled else [],
                "project_context": oauth_enabled,
                "bootstrap": False,
                "document_writes": False,
                "activity_ledger_persistence": oauth_enabled,
                "private_access_requires_explicit_grant": True}
    @mcp.tool()
    def life_launchpad(message: str = "", selected_action: str = "") -> dict:
        """Entry panel and phrase routing; no private chat or state access."""
        return launchpad(message=message, selected_action=selected_action or None)

    @mcp.tool()
    def life_start_full_protocol() -> dict:
        """Read the canonical E1–E12 structure without executing it."""
        return protocol()

    @mcp.tool()
    def life_readiness() -> dict:
        """Truthful public readiness: private continuity requires OAuth."""
        state=readiness()
        if oauth_enabled:
            state["private_workspace_memory"]="AVAILABLE_WITH_OAUTH_GRANTS"
            state["oauth_resource"]="https://lifemcp.upexflow.com/mcp"
        return state

    if oauth_enabled:
        from mcp.server.auth.middleware.auth_context import get_access_token
        from .oauth_context_tools import (
            provisioned_workspaces, workspace_context, start_full_progress, find_context
        )

        @mcp.tool()
        def life_login() -> dict:
            """Register this verified OAuth login for owner approval, without exposing any private documents."""
            return provisioned_workspaces(get_access_token())

        @mcp.tool()
        def life_areas() -> dict:
            """List only LIFE workspaces independently granted to this verified OAuth identity."""
            return provisioned_workspaces(get_access_token())

        @mcp.tool()
        def life_continue(workspace_key: str, query: str = "",
                          limit: int = 5) -> dict:
            """Read the latest REAL handoff, activities and verified document matches in one authorized LIFE workspace."""
            return workspace_context(get_access_token(),
                                     workspace_key=workspace_key,
                                     query=query, limit=limit)

        @mcp.tool()
        def life_find_context(query: str, limit: int = 5) -> dict:
            """Search verified text across OAuth-authorized LIFE workspaces and return canonical Drive IDs."""
            return find_context(get_access_token(), query=query, limit=limit)

        @mcp.tool()
        def life_start_full_state(workspace_key: str,
                                  execution_id: str) -> dict:
            """Read the verified E1–E12 progress of this specific authorized execution, never another IA's newest folder."""
            return start_full_progress(
                get_access_token(),workspace_key=workspace_key,
                execution_id=execution_id)

    if oauth_enabled:
        # mcp SDK appends "/" to a bare issuer URL via AnyHttpUrl.
        # RFC 9207 requires exact issuer equality; replace ONLY the public
        # metadata route while leaving the bearer-authenticated /mcp
        # handler and its middleware untouched. Fail closed on SDK changes.
        from starlette.routing import Route
        original_streamable_http_app = mcp.streamable_http_app

        def exact_issuer_http_app():
            app = original_streamable_http_app()
            path = "/.well-known/oauth-protected-resource/mcp"
            for index, route in enumerate(app.routes):
                if isinstance(route, Route) and route.path == path:
                    app.routes[index] = Route(
                        path, endpoint=canonical_protected_resource,
                        methods=["GET", "HEAD"])
                    return app
            raise RuntimeError("OAuth resource metadata route missing")

        mcp.streamable_http_app = exact_issuer_http_app

    return mcp


def main() -> None:
    build_server().run(transport="streamable-http")


if __name__ == "__main__":
    main()
