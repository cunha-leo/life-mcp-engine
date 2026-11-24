"""M48 admin-only one-time identity+nonce smoke, never an E1 receipt.

Run only from an authenticated root shell on the authorized VPS. Does not
expose a writer endpoint or issue delegated credentials to ChatGPT/n8n.
"""
from __future__ import annotations
import os
import secrets
import subprocess
import time

from .start_full_identity import sign_approval, verify_approval

CONTAINER="ai-hub_life-mcp-db.1.3hh6zvxtrvnti5ou923yivu9s"
POLICY_SHA256="6a2835269b3ae94ed9988338fa3a6703ec6c4dff53e9a5d680ac7ad64f244824"


class VPSAtomicNonceLedger:
    def consume_once(self, *, issuer: str, nonce: str, expires: int) -> bool:
        # All variables are validated by StartFullAuthorization SAFE_NAME
        # before invoking this ledger. SQL accepts no arbitrary input text.
        if not issuer.replace(":","").replace("-","").replace(".","").isalnum():
            raise ValueError("Unexpected issuer")
        if not nonce.isalnum() or len(nonce)>80:
            raise ValueError("Unexpected nonce")
        if not isinstance(expires,int) or expires<1:
            raise ValueError("Invalid expiry")
        sql=("BEGIN; SET LOCAL ROLE life_start_full_writer; "
             "INSERT INTO life.start_full_approval_nonces(issuer,nonce,expires_at) "
             f"VALUES('{issuer}','{nonce}',to_timestamp({expires})) "
             "ON CONFLICT(issuer,nonce) DO NOTHING RETURNING nonce; COMMIT;")
        proc=subprocess.run(
            ["docker","exec","-i",CONTAINER,"psql","-X","-v","ON_ERROR_STOP=1",
             "-U","postgres","-d","life_mcp_db","-At"],
            input=sql.encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            timeout=20,check=False)
        if proc.returncode:
            raise RuntimeError("Cannot atomically consume approved nonce")
        # One returned nonce means exactly one durable insertion.
        return proc.stdout.decode().splitlines().count(nonce)==1


def main():
    if os.geteuid()!=0:
        raise PermissionError("Root-owned host is required")
    issuer="vps:ssh-operator"
    nonce=secrets.token_hex(16)
    key=secrets.token_bytes(32)
    now=int(time.time())
    ticket=sign_approval(key=key,issuer=issuer,
        actor_id="operator:authorized-ssh",adapter_id="life-host-m48",
        execution_id="m48-homo-"+nonce[:12],workspace_key="core.registry",
        policy_sha256=POLICY_SHA256,expires_at=now+300,nonce=nonce)
    ledger=VPSAtomicNonceLedger()
    grant=verify_approval(ticket=ticket,key=key,ledger=ledger,
        trusted_issuer=issuer,now=now,
        expected_policy_sha256=POLICY_SHA256).grant
    grant.require("core.registry",write=True)
    try:
        verify_approval(ticket=ticket,key=key,ledger=ledger,
            trusted_issuer=issuer,now=now,
            expected_policy_sha256=POLICY_SHA256)
    except PermissionError as exc:
        if "consumed" not in str(exc):
            raise
    else:
        raise AssertionError("Replay token not denied")
    print("M48_HOST_IDENTITY_SIGNED_AND_DB_NONCE_VERIFIED")
    print("M48_REPLAY_PROTECTION_VERIFIED")
    print("M48_NO_STARTFULL_STAGES_EXECUTED")


if __name__=="__main__":
    main()
