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


def launchpad_action(context: LaunchpadContext) -> BootstrapAction:
    """Select an action, never execute E1-E11 or persist mutable state."""
    if context.status is ProjectStatus.BLOCKED:
        return BootstrapAction.BLOCK
    if not context.project_registered or context.status is ProjectStatus.UNKNOWN:
        return BootstrapAction.RESOLVE
    if context.status is ProjectStatus.NEW:
        if not context.newness_verified:
            return BootstrapAction.RESOLVE
        return BootstrapAction.INITIALIZE if context.policy_approved else BootstrapAction.REQUIRE_POLICY
    if context.bootstrap_stage is not None:
        if not 1 <= context.bootstrap_stage <= 11:
            raise ValueError("Invalid Start-Full stage")
        return BootstrapAction.RESUME_PARTIAL
    if context.status in (ProjectStatus.FAILED, ProjectStatus.STALE) or not context.checkpoint_verified:
        return BootstrapAction.RECONCILE
    return BootstrapAction.RESUME
