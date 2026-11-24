"""Host-issued Start-Full approval tickets. They NEVER authenticate a chat message.

The root-owned issuer must identify an operator through the VPS host BEFORE
issuing any approval. The model/n8n Data Table is not an issuer or identity
provider. A separately persisted nonce consumer prevents replay.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import base64
import hmac
import json
import re
from typing import Protocol

from .workspace_continuity_store import WorkspaceGrant

ALLOWED_KEYS=frozenset({"v","issuer","actor","adapter","execution","workspace",
                         "policy_sha256","expires","nonce"})
SAFE_NAME=re.compile(r"[A-Za-z0-9_.:@/-]{4,128}\Z")
SHA=re.compile(r"[0-9a-f]{64}\Z")


class NonceLedger(Protocol):
    def consume_once(self, *, issuer: str, nonce: str, expires: int) -> bool: ...


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    if not isinstance(text,str) or len(text)>8192 or not re.fullmatch(r"[A-Za-z0-9_-]+",text):
        raise PermissionError("Invalid approval ticket encoding")
    return base64.urlsafe_b64decode(text+"="*((-len(text))%4))


@dataclass(frozen=True)
class StartFullAuthorization:
    issuer: str
    actor_id: str
    adapter_id: str
    execution_id: str
    workspace_key: str
    policy_sha256: str
    expires_at: int
    nonce: str

    @property
    def grant(self) -> WorkspaceGrant:
        return WorkspaceGrant(actor_id=self.actor_id,adapter_id=self.adapter_id,
                              allowed_workspaces=frozenset({self.workspace_key}),
                              allow_write=True)


def sign_approval(*, key: bytes, issuer: str, actor_id: str,
                  adapter_id: str, execution_id: str, workspace_key: str,
                  policy_sha256: str, expires_at: int, nonce: str) -> str:
    """Only a trusted issuer may call this. Never expose it via MCP or n8n."""
    if len(key)<32:
        raise ValueError("Signing key must have at least 256 bits")
    data={"v":1,"issuer":issuer,"actor":actor_id,"adapter":adapter_id,
          "execution":execution_id,"workspace":workspace_key,
          "policy_sha256":policy_sha256,"expires":expires_at,"nonce":nonce}
    _validate(data)
    raw=json.dumps(data,sort_keys=True,separators=(",",":")).encode()
    return _b64(raw)+"."+_b64(hmac.new(key,raw,sha256).digest())


def _validate(data: dict) -> None:
    if not isinstance(data,dict) or set(data)!=ALLOWED_KEYS or data.get("v")!=1:
        raise PermissionError("Unexpected approval ticket contract")
    if not all(isinstance(data[k],str) and SAFE_NAME.fullmatch(data[k])
               for k in ("issuer","actor","adapter","execution","workspace","nonce")):
        raise PermissionError("Invalid trusted approval identity")
    if data["workspace"]!="core.registry":
        raise PermissionError("Workspace outside approved single-core scope")
    if not isinstance(data["policy_sha256"],str) or not SHA.fullmatch(data["policy_sha256"]):
        raise PermissionError("Explicit protocol policy digest missing")
    if not isinstance(data["expires"],int) or isinstance(data["expires"],bool):
        raise PermissionError("Invalid authorization expiry")


def verify_approval(*, ticket: str, key: bytes, ledger: NonceLedger,
                    trusted_issuer: str, now: int | None = None,
                    expected_policy_sha256: str) -> StartFullAuthorization:
    if len(key)<32 or not isinstance(ticket,str) or ticket.count(".")!=1:
        raise PermissionError("Approval signature or key missing")
    message,signature=ticket.split(".")
    raw=_unb64(message)
    expected=hmac.new(key,raw,sha256).digest()
    if not hmac.compare_digest(expected,_unb64(signature)):
        raise PermissionError("Approval signature invalid")
    try:
        data=json.loads(raw)
    except (ValueError,UnicodeDecodeError) as exc:
        raise PermissionError("Invalid approval JSON") from exc
    _validate(data)
    current=int(datetime.now(timezone.utc).timestamp()) if now is None else now
    if data["issuer"]!=trusted_issuer or data["policy_sha256"]!=expected_policy_sha256:
        raise PermissionError("Approval source or protocol policy mismatch")
    if not current<data["expires"]<=current+3600:
        raise PermissionError("Approval expired or outside 1-hour bound")
    # MUST be durable and atomic across all worker processes, not in memory.
    if not ledger.consume_once(issuer=data["issuer"],nonce=data["nonce"],
                               expires=data["expires"]):
        raise PermissionError("Approval already consumed")
    return StartFullAuthorization(data["issuer"],data["actor"],data["adapter"],
                                  data["execution"],data["workspace"],
                                  data["policy_sha256"],data["expires"],data["nonce"])
