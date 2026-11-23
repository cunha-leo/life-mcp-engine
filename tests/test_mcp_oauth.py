import pytest
from life_mcp.mcp_oauth import OAuthResourceConfig,validate_claims,OAuthConfigurationError

def config():
    return OAuthResourceConfig(
       issuer="https://auth.example.net",
       audience="https://life.example.net/mcp",
       jwks_uri="https://auth.example.net/jwks.json",
       required_scopes=frozenset({"life:recovery:read"}),
       allowed_clients=frozenset({"approved-chatgpt-client"}))

def valid():
    return {"iss":"https://auth.example.net","aud":"https://life.example.net/mcp",
      "exp":1300,"iat":1000,"nbf":1000,"sub":"actor-uuid",
      "client_id":"approved-chatgpt-client","scope":"openid life:recovery:read"}

def test_resource_claims():
    data=validate_claims(valid(),config(),now=1050)
    assert data.subject=="actor-uuid"
    assert data.audience=="https://life.example.net/mcp"
    assert "life:recovery:read" in data.scopes

@pytest.mark.parametrize("patch",[
    {"iss":"https://impostor.example.net"},
    {"aud":"https://other.example.net/mcp"},
    {"exp":1000},
    {"iat":1200},
    {"nbf":1200},
    {"exp":5000},
    {"sub":""},
    {"client_id":"unknown-client"},
    {"scope":"openid"},
    {"scope":[]},
    {"exp":True},
])
def test_invalid_claims_rejected(patch):
    claims={**valid(),**patch}
    with pytest.raises(PermissionError):
        validate_claims(claims,config(),now=1050)

def test_no_plaintext_or_cross_host_metadata():
    with pytest.raises(OAuthConfigurationError):
        OAuthResourceConfig(
            issuer="http://auth.example.net",
            audience="https://life.example.net/mcp",
            jwks_uri="https://auth.example.net/keys")
    with pytest.raises(OAuthConfigurationError):
        OAuthResourceConfig(
            issuer="https://auth.example.net",
            audience="https://life.example.net/mcp",
            jwks_uri="https://evil.example.net/keys")

def test_no_arbitrary_audience_path():
    with pytest.raises(OAuthConfigurationError):
        OAuthResourceConfig(
            issuer="https://auth.example.net",
            audience="https://life.example.net/anything",
            jwks_uri="https://auth.example.net/keys")
