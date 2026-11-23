"""Internal signed service assertions. Not an OAuth server or public MCP auth.

Trusted adapter must authenticate the end user by an approved upstream
mechanism and perform server-side scope lookup before issuing an assertion.
"""
from __future__ import annotations
import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from uuid import UUID
from .policy import AccessDenied
from .recovery_reader import VerifiedReadContext


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode(raw: str) -> bytes:
    if len(raw)>16000:
        raise AccessDenied("Token is too large")
    try:
        return base64.b64decode(raw+"="*(-len(raw)%4),altchars=b"-_",validate=True)
    except (ValueError,TypeError) as exc:
        raise AccessDenied("Invalid token encoding") from exc


@dataclass(frozen=True,slots=True)
class VerifiedSubject:
    """Result of a verified upstream identity + server-held ACL lookup."""
    actor_id: UUID
    identity_provider: str
    session_id: str


class ServiceAssertion:
    def __init__(self, key: bytes, *, audience: str="life-recovery-reader",
                 clock=time.time) -> None:
        if len(key)<32:
            raise ValueError("Strong server-only assertion key required")
        if not audience.strip():
            raise ValueError("Audience required")
        self._key=key
        self._audience=audience
        self._clock=clock

    def issue(self, *, subject: VerifiedSubject, project_id: UUID,
              allowed_sources: frozenset[UUID], policy_version: str,
              ttl_seconds: int=300) -> str:
        # Only a trusted internal adapter should access issue().
        if not 1<=ttl_seconds<=900:
            raise ValueError("TTL must be 1..900 seconds")
        if not allowed_sources or not policy_version.strip():
            raise AccessDenied("No project scope or active policy")
        if not subject.identity_provider.strip() or not subject.session_id.strip():
            raise AccessDenied("Identity not verified")
        now=int(self._clock())
        payload={"v":1,"aud":self._audience,"sub":str(subject.actor_id),
                 "iss":"life-trusted-adapter",
                 "idp":subject.identity_provider,"sid":subject.session_id,
                 "project":str(project_id),
                 "sources":sorted(str(source) for source in allowed_sources),
                 "policy":policy_version,"iat":now,
                 "exp":now+ttl_seconds,"nonce":secrets.token_hex(12)}
        body=_encode(json.dumps(payload,sort_keys=True,separators=(",",":")).encode("utf-8"))
        signature=_encode(hmac.digest(self._key,body.encode("ascii"),"sha256"))
        return body+"."+signature

    def verify(self, token: str, *, expected_project: UUID,
               trusted_policy_versions: dict[UUID,str],
               trusted_source_grants: dict[tuple[UUID,UUID],frozenset[UUID]]
               ) -> VerifiedReadContext:
        try:
            body,sig=token.split(".")
        except ValueError as exc:
            raise AccessDenied("Invalid signed assertion") from exc
        expected=_encode(hmac.digest(self._key,body.encode("ascii"),"sha256"))
        if not hmac.compare_digest(sig,expected):
            raise AccessDenied("Assertion signature invalid")
        try:
            payload=json.loads(_decode(body))
            exp=int(payload["exp"])
            iat=int(payload["iat"])
            project=UUID(payload["project"])
            actor=UUID(payload["sub"])
            sources=frozenset(UUID(s) for s in payload["sources"])
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            raise AccessDenied("Invalid assertion payload") from exc
        now=int(self._clock())
        if payload.get("v")!=1 or payload.get("aud")!=self._audience:
            raise AccessDenied("Unexpected assertion audience")
        if payload.get("iss")!="life-trusted-adapter":
            raise AccessDenied("Unexpected issuer")
        if exp<=now or iat>now+30 or exp-iat>900:
            raise AccessDenied("Expired or invalid lifetime")
        if project!=expected_project:
            raise AccessDenied("Project mismatch")
        if payload.get("policy")!=trusted_policy_versions.get(project):
            raise AccessDenied("Stale policy")
        allowed=trusted_source_grants.get((project,actor),frozenset())
        if not sources or not sources.issubset(allowed):
            raise AccessDenied("Source scope denied")
        if not str(payload.get("idp","")).strip() or not str(payload.get("sid","")).strip():
            raise AccessDenied("Missing identity provider or session")
        return VerifiedReadContext(
            actor_id=actor,project_id=project,
            session_id=payload["sid"],identity_provider=payload["idp"],
            identity_verified=True,project_authorized=True,
            policy_version=payload["policy"],source_ids=sources)
