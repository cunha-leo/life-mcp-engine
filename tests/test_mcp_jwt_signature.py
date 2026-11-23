import asyncio
from types import SimpleNamespace
import pytest
pytest.importorskip("jwt")
pytest.importorskip("cryptography")

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from life_mcp.mcp_oauth import OAuthResourceConfig,JWTAccessVerifier

CONFIG=OAuthResourceConfig(
    issuer="https://auth.example.net",
    audience="https://life.example.net/mcp",
    jwks_uri="https://auth.example.net/jwks.json",
    allowed_clients=frozenset({"chatgpt-approved"}))

def make_verifier(pubkey):
    verifier=JWTAccessVerifier(CONFIG)
    verifier._keys=SimpleNamespace(get_signing_key_from_jwt=lambda token: SimpleNamespace(key=pubkey))
    return verifier

def test_valid_jwt_signature_verified(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    public=private.public_key()
    import time
    now=int(time.time())
    payload={"iss":CONFIG.issuer,"aud":CONFIG.audience,"sub":"actor-123",
             "client_id":"chatgpt-approved","scope":"life:recovery:read",
             "iat":now-10,"nbf":now-10,"exp":now+300}
    token=jwt.encode(payload,private,algorithm="RS256")
    verifier=make_verifier(public)
    authenticated=asyncio.run(verifier.verify_token(token))
    assert authenticated is not None
    assert authenticated.subject=="actor-123"
    assert authenticated.client_id=="chatgpt-approved"
    assert authenticated.resource==CONFIG.audience

def test_wrong_signature_is_rejected():
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    incorrect=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    payload={"iss":CONFIG.issuer,"aud":CONFIG.audience,"sub":"actor-123",
             "client_id":"chatgpt-approved","scope":"life:recovery:read",
             "iat":1800000000,"exp":1800000300}
    token=jwt.encode(payload,private,algorithm="RS256")
    verifier=make_verifier(incorrect.public_key())
    assert asyncio.run(verifier.verify_token(token)) is None
