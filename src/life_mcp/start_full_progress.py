"""Immutable Start-Full progress receipts for protocol v1.5 and proposed v1.6.

This is a pure, side-effect-free contract. The hosting, authenticated adapter
must store each receipt in the permitted progress area and verify its sources
before marking it completed. Finding the "latest" folder is NOT authorization
to resume an execution belonging to another IA.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
import json
import re


STAGE_LIMITS = {"v1.5": 11, "v1.6": 12}


@dataclass(frozen=True)
class VerifiedStage:
    stage: int
    execution_id: str
    adapter_id: str
    workspace_key: str
    source_fingerprint: str
    source_refs: tuple[str, ...]
    checkpoint_ref: str
    checkpoint_digest: str
    missing_sources: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not all((self.execution_id, self.adapter_id, self.workspace_key,
                    self.source_fingerprint, self.checkpoint_ref)):
            raise ValueError("Incomplete stage receipt identity")
        if (not self.source_refs or self.missing_sources or
                not re.fullmatch(r"[0-9a-f]{64}", self.checkpoint_digest)):
            raise ValueError("Stage is not fully verifiable")


@dataclass(frozen=True)
class StartFullRun:
    execution_id: str
    adapter_id: str
    workspace_key: str
    protocol: str
    source_fingerprint: str
    stages: tuple[VerifiedStage, ...] = ()

    def __post_init__(self) -> None:
        if not all((self.execution_id, self.adapter_id, self.workspace_key,
                    self.source_fingerprint)):
            raise ValueError("Start-Full identity and snapshot required")
        if self.protocol not in STAGE_LIMITS:
            raise ValueError("Unsupported Start-Full protocol")
        if len(self.stages) > STAGE_LIMITS[self.protocol]:
            raise ValueError("Stage count exceeds version")
        for index, receipt in enumerate(self.stages, 1):
            if (receipt.stage != index or receipt.execution_id != self.execution_id
                    or receipt.adapter_id != self.adapter_id
                    or receipt.workspace_key != self.workspace_key
                    or receipt.source_fingerprint != self.source_fingerprint):
                raise ValueError("Stage lineage or order mismatch")

    @property
    def completed_stage(self) -> int:
        return len(self.stages)

    @property
    def next_stage(self) -> int | None:
        n = self.completed_stage + 1
        return n if n <= STAGE_LIMITS[self.protocol] else None

    @property
    def completed(self) -> bool:
        return self.next_stage is None

    def record(self, receipt: VerifiedStage) -> "StartFullRun":
        """Idempotent, consecutive checkpoint advancement only."""
        if 1 <= receipt.stage <= self.completed_stage:
            if self.stages[receipt.stage - 1] == receipt:
                return self
            raise ValueError("Conflicting immutable checkpoint")
        if receipt.stage != self.next_stage:
            raise ValueError("Cannot skip or repeat Start-Full stage")
        return replace(self, stages=self.stages + (receipt,))

    def resume_from(self, *, trusted_execution_id: str, trusted_adapter_id: str,
                    trusted_workspace_key: str, current_source_fingerprint: str) -> dict:
        if (trusted_execution_id != self.execution_id
                or trusted_adapter_id != self.adapter_id
                or trusted_workspace_key != self.workspace_key):
            raise PermissionError("Cannot resume another execution or IA")
        if current_source_fingerprint != self.source_fingerprint:
            return {"status":"STALE","action":"RECONCILE_SOURCES",
                    "next_stage":self.next_stage, "restarted":False}
        return {"status":"COMPLETED" if self.completed else "RESUMABLE",
                "action":"RESUME_CONTEXT" if self.completed else "RESUME_START_FULL",
                "next_stage":self.next_stage, "restarted":False}


def checkpoint_digest(*, execution_id: str, stage: int,
                      source_refs: tuple[str, ...], content: bytes) -> str:
    if not execution_id or stage < 1 or not source_refs or not content:
        raise ValueError("Checkpoint evidence is incomplete")
    payload = json.dumps({"execution":execution_id,"stage":stage,"sources":source_refs},
                         ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()
    return sha256(payload + b"\0" + content).hexdigest()


def legacy_upgrade_plan(run: StartFullRun, *, standing_policy_approved: bool) -> dict:
    """Do not retroactively declare E12 read after an old E11 completion."""
    if run.protocol != "v1.5" or not run.completed:
        raise ValueError("Only a completed v1.5 run may be extended")
    return {
        "status":"ELIGIBLE_FOR_E12" if standing_policy_approved else "NEEDS_APPROVAL",
        "previous_execution":run.execution_id,
        "completed_e1_e11_verified":True,
        "e12_verified":False,
        "next_action":"START_NEW_V16_EXTENSION_E12_ONLY" if standing_policy_approved
                       else "REVIEW_PROTOCOL_UPGRADE",
        "do_not_rewrite_legacy_checkpoints":True,
    }
