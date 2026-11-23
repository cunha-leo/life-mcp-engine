import pytest


def test_oauth_preview_metadata_and_unauthorized_request(monkeypatch):
    pytest.importorskip("mcp")
    pytest.importorskip("jwt")
    from starlette.testclient import TestClient
    from life_mcp.mcp_oauth_preview import build_oauth_preview
    monkeypatch.setenv("LIFE_OAUTH_ISSUER","https://auth.example.net")
    monkeypatch.setenv("LIFE_OAUTH_JWKS_URI","https://auth.example.net/jwks.json")
    monkeypatch.setenv("LIFE_OAUTH_RESOURCE","https://life.example.net/mcp")
    monkeypatch.setenv("LIFE_OAUTH_ALLOWED_CLIENTS","approved-chatgpt-client")
    srv=build_oauth_preview()
    app=srv.streamable_http_app()
    with TestClient(app) as client:
        response=client.get("/.well-known/oauth-protected-resource/mcp")
        assert response.status_code==200
        data=response.json()
        assert data["resource"]=="https://life.example.net/mcp"
        assert "https://auth.example.net/" in data["authorization_servers"]
        blocked=client.post("/mcp",json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}},
                            headers={"Accept":"application/json,text/event-stream","Content-Type":"application/json"})
        assert blocked.status_code==401
        assert "www-authenticate" in blocked.headers


def test_oauth_preview_rejects_missing_config(monkeypatch):
    pytest.importorskip("mcp")
    for k in ("LIFE_OAUTH_ISSUER","LIFE_OAUTH_JWKS_URI","LIFE_OAUTH_RESOURCE","LIFE_OAUTH_ALLOWED_CLIENTS"):
        monkeypatch.delenv(k,raising=False)
    from life_mcp.mcp_oauth_preview import build_oauth_preview
    with pytest.raises(RuntimeError,match="Missing"):
        build_oauth_preview()
