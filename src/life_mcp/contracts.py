"""Typed contracts for LIFE projects, runtime identity and provenance.

This module does not perform Start-Full or access canonical documents.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Literal


class ProjectStatus(str, Enum):
    NEW = "NEW"
    IN_PROGRESS = "IN_PROGRESS"
    INTERRUPTED = "INTERRUPTED"
    COMPLETED = "COMPLETED"
    STALE = "STALE"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    UNKNOWN = "UNKNOWN"


class ResultStatus(str, Enum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    ATTEMPTED = "ATTEMPTED"
    COMPLETED = "COMPLETED"
    VALIDATED = "VALIDATED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


class Operation(str, Enum):
    READ_CONTEXT = "read_context"
    READ_STATUS = "read_status"
    WRITE_DOCUMENT = "write_document"
    START_FULL = "start_full"
    RECORD_CHECKPOINT = "record_checkpoint"
    RECORD_ACTIVITY = "record_activity"


@dataclass(frozen=True, slots=True)
class ProjectProfile:
    project_id: str
    domain: str
    scope_manifest_ref: str
    policy_version: str
    allowed_source_refs: tuple[str, ...] = ()
    denied_source_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for attr in ("project_id", "domain", "scope_manifest_ref", "policy_version"):
            if not getattr(self, attr).strip():
                raise ValueError(f"{attr} cannot be empty")
        if set(self.allowed_source_refs) & set(self.denied_source_refs):
            raise ValueError("A source cannot be both allowed and denied")


@dataclass(frozen=True, slots=True)
class RuntimeIdentity:
    adapter_id: str
    execution_id: str
    session_id: str | None = None
    provider: str | None = None
    model_id: str | None = None
    surface: str = "unknown"
    agent_runtime: str = "unknown"
    inference_runtime: str = "unknown"
    identity_confidence: Literal["verified", "declared", "inferred", "unknown"] = "unknown"

    def __post_init__(self) -> None:
        if not self.adapter_id or not self.execution_id:
            raise ValueError("adapter_id and execution_id are required")


@dataclass(frozen=True, slots=True)
class ProjectState:
    project_id: str
    state: ProjectStatus = ProjectStatus.UNKNOWN
    revision: int = 0
    bootstrap_execution_id: str | None = None
    source_fingerprint: str | None = None
    context_matrix_ref: str | None = None
    latest_checkpoint_ref: str | None = None
    last_verified_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.project_id:
            raise ValueError("project_id is required")
        if self.revision < 0:
            raise ValueError("revision cannot be negative")


@dataclass(frozen=True, slots=True)
class ActivityEvent:
    event_id: str
    idempotency_key: str
    project_id: str
    execution_id: str
    operation: str
    status: ResultStatus
    actor: RuntimeIdentity
    recorded_at: datetime
    approved_by: str | None = None
    executed_by: str | None = None
    validated_by: str | None = None
    evidence_refs: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not all((self.event_id, self.idempotency_key, self.project_id, self.execution_id, self.operation)):
            raise ValueError("ActivityEvent identity and operation must be present")
        if self.execution_id != self.actor.execution_id:
            raise ValueError("actor execution_id must match event execution_id")
        if self.recorded_at.tzinfo is None:
            raise ValueError("recorded_at must be timezone aware")
        if self.status is ResultStatus.VALIDATED and not self.evidence_refs:
            raise ValueError("VALIDATED requires evidence_refs")


@dataclass(frozen=True, slots=True)
class ContextPackage:
    project_id: str
    selected_refs: tuple[str, ...]
    source_fingerprint: str | None
    status: str = "READ_ONLY_REFS"
