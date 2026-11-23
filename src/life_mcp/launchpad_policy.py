"""Launchpad policy: automatic project bootstrap only with verified newness.

Distinguishes auto-invocation from the permissions to read/write: an operator-
approved standing policy can authorize normal initialization, while project
creation and other unsafe writes still go through their own permission gates.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .contracts import ProjectStatus


class BootstrapAction(str, Enum):
    RESOLVE = "RESOLVE_PROJECT"
    INITIALIZE = "AUTO_START_FULL"
    RESUME = "RESUME"
    RESUME_PARTIAL = "RESUME_START_FULL"
    RECONCILE = "RECONCILE"
    BLOCK = "BLOCK"
    REQUIRE_POLICY = "REQUIRE_BOOTSTRAP_POLICY"


@dataclass(frozen=True)
class LaunchpadContext:
    status: ProjectStatus
    project_registered: bool
    newness_verified: bool
    policy_approved: bool
    checkpoint_verified: bool
    bootstrap_stage: int | None = None
    start_full_protocol: str = "v1.5"


def launchpad_action(context: LaunchpadContext) -> BootstrapAction:
    """Choose a safe action; never run stages or persist mutable state."""
    limits = {"v1.5": 11, "v1.6": 12}
    if context.start_full_protocol not in limits:
        raise ValueError("Unknown Start-Full protocol version")
    max_stage = limits[context.start_full_protocol]
    if context.status is ProjectStatus.BLOCKED:
        return BootstrapAction.BLOCK
    if not context.project_registered or context.status is ProjectStatus.UNKNOWN:
        return BootstrapAction.RESOLVE
    if context.status is ProjectStatus.NEW:
        if not context.newness_verified:
            return BootstrapAction.RESOLVE
        return BootstrapAction.INITIALIZE if context.policy_approved else BootstrapAction.REQUIRE_POLICY
    if context.bootstrap_stage is not None:
        if not 1 <= context.bootstrap_stage <= max_stage:
            raise ValueError("Invalid Start-Full stage")
        return BootstrapAction.RESUME_PARTIAL
    if context.status in (ProjectStatus.FAILED, ProjectStatus.STALE) or not context.checkpoint_verified:
        return BootstrapAction.RECONCILE
    return BootstrapAction.RESUME
