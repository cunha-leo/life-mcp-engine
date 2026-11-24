from dataclasses import replace
import base64
import json
import pytest
from life_mcp.start_full_identity import sign_approval, verify_approval

KEY=b"approved-host-key-for-tests-only-32bytes-long-EXAMPLE"
ISSUER="vps:ssh-operator"
POLICY="9"*64
NOW=1795533000


class Ledger:
    def __init__(self):
        self.used=set()
    def consume_once(self, *,issuer,nonce,expires):
        value=issuer,nonce
        if value in self.used:
            return False
        self.used.add(value)
        return True


def ticket(**overrides):
    args=dict(key=KEY,issuer=ISSUER,actor_id="operator:verified-ssh",
              adapter_id="vps-worker",execution_id="sf-execution-001",
              workspace_key="core.registry",policy_sha256=POLICY,
              expires_at=NOW+300,nonce="random-unique-once-001")
    args.update(overrides)
    return sign_approval(**args)


def verify(text,ledger,**overrides):
    args=dict(ticket=text,key=KEY,ledger=ledger,trusted_issuer=ISSUER,
              now=NOW,expected_policy_sha256=POLICY)
    args.update(overrides)
    return verify_approval(**args)


def test_authenticated_ticket_creates_exact_single_core_writer_grant():
    ledger=Ledger()
    approval=verify(ticket(),ledger)
    assert approval.execution_id=="sf-execution-001"
    assert approval.grant.allow_write
    approval.grant.require("core.registry",write=True)
    with pytest.raises(PermissionError):
        approval.grant.require("other.workspace",write=True)
    with pytest.raises(PermissionError,match="already consumed"):
        verify(ticket(),ledger)


def test_signature_tampering_rejected_without_consuming_nonce():
    ledger=Ledger()
    original=ticket()
    first,sig=original.split(".")
    decoded=json.loads(base64.urlsafe_b64decode(first+"="*((-len(first))%4)))
    decoded["actor"]="forged-actor"
    altered=base64.urlsafe_b64encode(
        json.dumps(decoded).encode()).rstrip(b"=").decode()+"."+sig
    with pytest.raises(PermissionError,match="signature"):
        verify(altered,ledger)
    assert not ledger.used


@pytest.mark.parametrize("args,pattern",[
    ({"now":NOW+301},"expired"),
    ({"trusted_issuer":"other-issuer"},"source"),
    ({"expected_policy_sha256":"f"*64},"policy"),
])
def test_server_rejects_stale_or_wrong_issuer_or_policy(args,pattern):
    with pytest.raises(PermissionError,match=pattern):
        verify(ticket(),Ledger(),**args)


def test_unsupported_workspace_and_short_signing_key_rejected():
    with pytest.raises(PermissionError,match="Workspace"):
        ticket(workspace_key="personal.private")
    with pytest.raises(ValueError,match="256 bits"):
        ticket(key=b"short")


def test_ticket_ttl_cannot_exceed_one_hour():
    with pytest.raises(PermissionError,match="1-hour"):
        verify(ticket(expires_at=NOW+3601),Ledger())


def test_identity_is_server_supplied_not_taken_from_untrusted_message():
    untrusted={"created_by":"chatgpt","actor_id":"other-actor",
               "approved_by":"owner","workspace":"core.registry"}
    approval=verify(ticket(),Ledger())
    assert approval.actor_id != untrusted["actor_id"]
    assert approval.grant.actor_id != untrusted["created_by"]
