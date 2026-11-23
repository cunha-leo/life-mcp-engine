"""R13 continuity routing: provider-neutral, fail-closed and side-effect free.

Trusted adapters must resolve actor, project access, registry state and source
revisions outside this module. Untrusted model text never grants permissions.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from hashlib import sha256
import json

from .contracts import ProjectProfile, ProjectState, ProjectStatus, Operation
from .policy import PermissionGuard, Authorization, AccessDenied


@dataclass(frozen=True)
class Source:
    ref: str
    revision: str
    kind: str
    project_id: str
    verified: bool = False
    priority: int = 50
    digest: str | None = None


@dataclass(frozen=True)
class Request:
    request_id: str
    actor_id: str
    adapter_id: str
    surface: str
    project_id: str | None = None
    limit: int = 8


def build_plan(request: Request, *, verified_actor: str,
               allowed_projects: frozenset[str],
               profile: ProjectProfile | None = None,
               state: ProjectState | None = None,
               sources: tuple[Source, ...] = ()) -> dict:
    """Prepare context and stewardship *plans*, never perform Start-Full/writes.

    Verification arguments must come from trusted server-side authentication.
    Do not populate verified_actor or allowed_projects from the request JSON.
    """
    if not request.request_id or not request.actor_id or not request.adapter_id:
        raise ValueError('Missing correlation or adapter identity')
    if not 1 <= request.limit <= 20:
        raise ValueError('Invalid source limit')
    if verified_actor != request.actor_id or not verified_actor:
        raise AccessDenied('Unverified actor')
    if profile is None or state is None:
        return {'contract': 'life.continuity.plan.v1', 'request_id': request.request_id,
                'project_id': None, 'status': 'UNKNOWN', 'action': 'RESOLVE_PROJECT',
                'sources': [], 'verified': False, 'next': ['resolve_project_from_registry'],
                'warning': 'UNKNOWN is not NEW'}
    if (profile.project_id not in allowed_projects or state.project_id != profile.project_id
            or request.project_id not in (None, profile.project_id)):
        raise AccessDenied('Project scope mismatch')
    status = state.state
    if status is ProjectStatus.UNKNOWN:
        action = 'RESOLVE_PROJECT'
    elif status is ProjectStatus.NEW:
        action = 'OFFER_START_FULL_WITH_EXPLICIT_AUTHORIZATION'
    elif status in (ProjectStatus.FAILED, ProjectStatus.STALE):
        action = 'RECONCILE'
    elif status is ProjectStatus.BLOCKED:
        action = 'BLOCKED'
    elif status is ProjectStatus.INTERRUPTED and state.bootstrap_execution_id and not state.context_matrix_ref:
        action = 'RESUME_START_FULL_FROM_VERIFIED_STAGE'
    else:
        action = 'RESUME'
    # A blocked or unknown state cannot leak source references or propose work.
    if action in ('BLOCKED', 'RESOLVE_PROJECT'):
        return {
            'contract': 'life.continuity.plan.v1', 'request_id': request.request_id,
            'project_id': profile.project_id, 'status': status.value, 'action': action,
            'checkpoint': None, 'context_matrix': None, 'sources': [],
            'source_fingerprint': None, 'verified': False,
            'next': [] if action == 'BLOCKED' else ['verify_project_state_with_registry'],
            'warning': 'Blocked project' if action == 'BLOCKED' else 'UNKNOWN is not NEW',
        }
    guard = PermissionGuard()
    eligible = []
    for source in sources:
        if not source.verified or source.project_id != profile.project_id:
            continue
        try:
            guard.require(profile, Authorization(request.actor_id, Operation.READ_CONTEXT,
                                                profile.project_id, source.ref))
        except AccessDenied:
            continue
        eligible.append(source)
    eligible.sort(key=lambda s: (s.priority, s.ref, s.revision))
    selected = [asdict(s) for s in eligible[:request.limit]]
    digest = sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()
    return {
        'contract': 'life.continuity.plan.v1', 'request_id': request.request_id,
        'project_id': profile.project_id, 'status': status.value, 'action': action,
        'checkpoint': state.latest_checkpoint_ref,
        'context_matrix': state.context_matrix_ref,
        'sources': selected, 'source_fingerprint': digest, 'verified': False,
        'next': ['fetch_selected_sources_with_citations', 'assemble_context_package',
                 'record_verified_execution_if_authorized',
                 'steward_propose_diff_with_source_revision',
                 'apply_only_after_permission_and_readback',
                 'checkpoint_after_verified_milestone'],
        'warning': 'Planner does not read documents, authorize writes or execute E1-E11',
    }
