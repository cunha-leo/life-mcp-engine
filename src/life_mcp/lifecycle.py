"""Guarded project state transitions; UNKNOWN is not NEW."""
from dataclasses import replace
from .contracts import ProjectState, ProjectStatus


_TRANSITIONS: dict[ProjectStatus, frozenset[ProjectStatus]] = {
    ProjectStatus.UNKNOWN: frozenset({ProjectStatus.NEW, ProjectStatus.BLOCKED}),
    ProjectStatus.NEW: frozenset({ProjectStatus.IN_PROGRESS, ProjectStatus.BLOCKED}),
    ProjectStatus.IN_PROGRESS: frozenset({ProjectStatus.INTERRUPTED, ProjectStatus.COMPLETED, ProjectStatus.FAILED, ProjectStatus.BLOCKED}),
    ProjectStatus.INTERRUPTED: frozenset({ProjectStatus.IN_PROGRESS, ProjectStatus.FAILED, ProjectStatus.BLOCKED}),
    ProjectStatus.COMPLETED: frozenset({ProjectStatus.STALE, ProjectStatus.BLOCKED}),
    ProjectStatus.STALE: frozenset({ProjectStatus.IN_PROGRESS, ProjectStatus.BLOCKED}),
    ProjectStatus.FAILED: frozenset({ProjectStatus.IN_PROGRESS, ProjectStatus.BLOCKED}),
    ProjectStatus.BLOCKED: frozenset({ProjectStatus.UNKNOWN}),
}


def transition(state: ProjectState, target: ProjectStatus, *, verified: bool = False,
               bootstrap_execution_id: str | None = None) -> ProjectState:
    if target not in _TRANSITIONS[state.state]:
        raise ValueError(f"Invalid transition: {state.state.value} -> {target.value}")
    if state.state is ProjectStatus.UNKNOWN and target is ProjectStatus.NEW and not verified:
        raise ValueError("UNKNOWN -> NEW requires evidence of new project")
    if target is ProjectStatus.COMPLETED and (not verified or not bootstrap_execution_id):
        raise ValueError("COMPLETED requires verified evidence and bootstrap execution id")
    return replace(state, state=target, revision=state.revision+1,
                   bootstrap_execution_id=bootstrap_execution_id or state.bootstrap_execution_id)
