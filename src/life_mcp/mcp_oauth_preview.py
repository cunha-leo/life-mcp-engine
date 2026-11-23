"""Opt-in OAuth protected MCP staging server.

Separate entrypoint from mcp_http production diagnostics. Never expose
Recovery data until identity-to-actor mapping and PostgreSQL isolation pass.
"""
from __future__ import annotations

import os

from .mcp_oauth import OAuthResourceConfig,JWTAccessVerifier


def build_oauth_preview():
    from mcp.server.fastmcp import FastMCP
    from mcp.server.auth.middleware.auth_context import get_access_token
    from mcp.server.auth.settings import AuthSettings
    from pydantic import AnyHttpUrl

    expected=("LIFE_OAUTH_ISSUER","LIFE_OAUTH_JWKS_URI","LIFE_OAUTH_RESOURCE")
    missing=[v for v in expected if not os.environ.get(v)]
    if missing:
        raise RuntimeError("Missing OAuth configuration: "+",".join(missing))
    resource=OAuthResourceConfig(
        issuer=os.environ["LIFE_OAUTH_ISSUER"],
        jwks_uri=os.environ["LIFE_OAUTH_JWKS_URI"],
        audience=os.environ["LIFE_OAUTH_RESOURCE"],
        allowed_clients=frozenset(os.environ.get("LIFE_OAUTH_ALLOWED_CLIENTS","").split())
    )
    if not resource.allowed_clients:
        raise RuntimeError("At least one approved OAuth client ID is required")
    server=FastMCP(
        "LIFE MCP — OAuth staging",
        host=os.environ.get("LIFE_HTTP_HOST","127.0.0.1"),
        port=int(os.environ.get("LIFE_HTTP_PORT","8100")),
        stateless_http=True,json_response=True,
        token_verifier=JWTAccessVerifier(resource),
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(resource.issuer),
            resource_server_url=AnyHttpUrl(resource.audience),
            required_scopes=sorted(resource.required_scopes),
            validate_token_resource=True
        )
    )

    @server.tool()
    def life_authenticated_status()->dict[str,str]:
        """Read-only authenticated diagnostic; does not access private LIFE data."""
        access=get_access_token()
        if access is None:
            raise PermissionError("OAuth access token required")
        return {"status":"OAUTH_STAGING_AUTHENTICATED",
                "client_id":access.client_id,
                "data_access":"DISABLED",
                "database_queries":"DISABLED"}

    return server


def main()->None:
    build_oauth_preview().run(transport="streamable-http")


if __name__=="__main__":
    main()
