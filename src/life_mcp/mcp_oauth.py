"""OAuth resource-server verification for a future LIFE MCP endpoint.

No route or MCP tool is exposed by importing this module. Production requires
a trustworthy OIDC issuer and approved JWT signing key distribution.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse


class OAuthConfigurationError(ValueError):
    pass


def _https_url(value: str, *, label: str) -> str:
    parsed=urlparse(value)
    if parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise OAuthConfigurationError(f"{label} must be an HTTPS URL without credentials/fragment")
    return value.rstrip("/")


@dataclass(frozen=True, slots=True)
class OAuthResourceConfig:
    issuer: str
    audience: str
    jwks_uri: str
    required_scopes: frozenset[str] = frozenset({"life:recovery:read"})
    allowed_clients: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        issuer=_https_url(self.issuer,label="issuer")
        audience=_https_url(self.audience,label="audience")
        jwks=_https_url(self.jwks_uri,label="jwks_uri")
        if urlparse(jwks).hostname!=urlparse(issuer).hostname:
            raise OAuthConfigurationError("JWKS host must match trusted issuer")
        if not self.required_scopes or any(not x.strip() for x in self.required_scopes):
            raise OAuthConfigurationError("At least one required scope")
        if urlparse(audience).path.rstrip("/")!="/mcp":
            raise OAuthConfigurationError("Audience must be canonical /mcp endpoint")
        object.__setattr__(self,"issuer",issuer)
        object.__setattr__(self,"audience",audience)
        object.__setattr__(self,"jwks_uri",jwks)


@dataclass(frozen=True, slots=True)
class VerifiedOAuthClaims:
    subject: str
    client_id: str
    scopes: frozenset[str]
    expires_at: int
    issuer: str
    audience: str


def validate_claims(
    claims: dict[str,Any], config: OAuthResourceConfig,
    *, now: int|None=None
) -> VerifiedOAuthClaims:
    """Checks invariants AFTER signature verification. Never accept unverified payloads."""
    epoch=int(datetime.now(timezone.utc).timestamp()) if now is None else now
    if claims.get("iss")!=config.issuer:
        raise PermissionError("Issuer rejected")
    aud=claims.get("aud")
    audiences={aud} if isinstance(aud,str) else set(aud) if isinstance(aud,list) and all(isinstance(v,str) for v in aud) else set()
    if config.audience not in audiences:
        raise PermissionError("Audience rejected")
    exp=claims.get("exp"); iat=claims.get("iat"); nbf=claims.get("nbf",iat)
    if any(isinstance(v,bool) or not isinstance(v,int) for v in (exp,iat,nbf)):
        raise PermissionError("Token timestamps missing or invalid")
    if exp<=epoch or iat>epoch+30 or nbf>epoch+30:
        raise PermissionError("Token expired or not yet valid")
    if exp-iat>3600 or exp<=iat:
        raise PermissionError("Token lifetime not permitted")
    subject=claims.get("sub")
    client=claims.get("client_id") or claims.get("azp")
    if not isinstance(subject,str) or not subject.strip() or not isinstance(client,str) or not client.strip():
        raise PermissionError("Missing subject or OAuth client identity")
    if config.allowed_clients and client not in config.allowed_clients:
        raise PermissionError("Client not registered")
    raw_scopes=claims.get("scope","")
    if not isinstance(raw_scopes,str):
        raise PermissionError("Invalid scope representation")
    scopes=frozenset(raw_scopes.split())
    if not config.required_scopes.issubset(scopes):
        raise PermissionError("Required scope missing")
    return VerifiedOAuthClaims(subject.strip(),client.strip(),scopes,exp,config.issuer,config.audience)


class JWTAccessVerifier:
    """Validates RS256 JWT signatures against trusted JWKS and claim constraints.

    Requires optional dependency PyJWT[crypto]. This verifier is not a login or
    consent provider. Authelia OIDC client + protected resource metadata needed.
    """

    def __init__(self, config: OAuthResourceConfig):
        try:
            import jwt
        except ImportError as exc:
            raise RuntimeError('Install OAuth extra: pip install -e ".[oauth]"') from exc
        self._config=config
        self._jwt=jwt
        self._keys=jwt.PyJWKClient(config.jwks_uri,cache_jwk_set=True,lifespan=300,timeout=5)

    async def verify_token(self, token: str):
        """MCP SDK TokenVerifier shape: AccessToken or None, deny by default."""
        try:
            signing_key=self._keys.get_signing_key_from_jwt(token)
            payload=self._jwt.decode(
                token,signing_key.key,algorithms=["RS256"],audience=self._config.audience,
                issuer=self._config.issuer,
                options={"require":["sub","exp","iat","aud","iss"],"verify_aud":True},
                leeway=30
            )
            claims=validate_claims(payload,self._config)
            from mcp.server.auth.provider import AccessToken
            return AccessToken(token=token,client_id=claims.client_id,
                               scopes=sorted(claims.scopes),
                               resource=claims.audience,subject=claims.subject,
                               expires_at=claims.expires_at)
        except Exception:
            # Don't leak secrets, claims, JWTs, or network internals in auth responses.
            return None
