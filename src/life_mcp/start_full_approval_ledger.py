"""Atomic replay guard for one-time Start-Full administrative approvals.

Only the trusted writer service uses this connection. Not exposed to n8n
Data Table, reader role or user-authored workflow input.
"""
from __future__ import annotations

import re
from typing import Callable

SAFE_NONCE=re.compile(r"[A-Za-z0-9_.:@/-]{4,128}\Z")


class PostgresApprovalNonceLedger:
    def __init__(self, connect: Callable):
        self._connect=connect

    def consume_once(self, *, issuer: str, nonce: str, expires: int) -> bool:
        if not SAFE_NONCE.fullmatch(issuer) or not SAFE_NONCE.fullmatch(nonce):
            raise ValueError("Invalid trusted nonce")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO life.start_full_approval_nonces "
                    "(issuer,nonce,expires_at) "
                    "SELECT %s,%s,to_timestamp(%s) "
                    "WHERE to_timestamp(%s)>now() "
                    "ON CONFLICT(issuer,nonce) DO NOTHING "
                    "RETURNING nonce",
                    (issuer,nonce,expires,expires))
                inserted=cur.fetchone()
            conn.commit()
        return inserted is not None
