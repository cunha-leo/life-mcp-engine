"""Limited canonical-source discovery when project state is UNKNOWN.

This is not normal RESUME and not Start-Full. Used only after verified project
authorization, with protected source grants, to investigate missing state.
"""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256

from .continuity_runtime import Request
from .continuity_service import TrustedAccess, CanonicalRepository, RetrievedSource

SAFE_DISCOVERY_KINDS = frozenset({'start', 'contract', 'architecture'})


def discover_context(request: Request, access: TrustedAccess,
                     repository: CanonicalRepository, *,
                     max_sources: int = 5, max_chars: int = 3000) -> dict:
    if request.actor_id != access.actor_id or request.adapter_id != access.adapter_id:
        raise PermissionError('Unverified adapter/actor')
    if not 1 <= max_sources <= 10 or not 128 <= max_chars <= 10000:
        raise ValueError('Invalid discovery budget')
    project = repository.resolve_project(request.project_id, access)
    if project is None:
        return {'contract': 'life.context.discovery.v1', 'request_id': request.request_id,
                'action': 'RESOLVE_PROJECT', 'evidence_status': 'UNAVAILABLE',
                'project_id': None, 'sources': [], 'errors': ['PROJECT_UNRESOLVED']}
    profile, state = project
    if profile.project_id not in access.authorized_projects:
        raise PermissionError('Project not authorized')
    if state.state.value == 'BLOCKED':
        return {'contract': 'life.context.discovery.v1', 'request_id': request.request_id,
                'action': 'BLOCKED', 'evidence_status': 'UNAVAILABLE',
                'project_id': profile.project_id, 'sources': [], 'errors': ['PROJECT_BLOCKED']}
    if state.state.value != 'UNKNOWN':
        return {'contract': 'life.context.discovery.v1', 'request_id': request.request_id,
                'action': 'USE_NORMAL_CONTINUITY', 'evidence_status': 'UNAVAILABLE',
                'project_id': profile.project_id, 'sources': [], 'errors': []}
    allowed=set(profile.allowed_source_refs)
    candidates=[s for s in repository.list_sources(profile.project_id, access)
                if s.verified and s.project_id==profile.project_id
                and s.ref in allowed and s.kind in SAFE_DISCOVERY_KINDS and s.digest]
    candidates.sort(key=lambda s:(s.priority,s.ref,s.revision))
    sources=[]
    errors=[]
    for source in candidates[:max_sources]:
        try:
            payload=repository.read_source(source.ref,source.revision,access)
            if sha256(payload).hexdigest()!=source.digest:
                errors.append(f'SOURCE_DIGEST_MISMATCH:{source.ref}')
                continue
            decoded=payload.decode('utf-8')
        except (OSError, ValueError, UnicodeError, PermissionError):
            errors.append(f'SOURCE_READ_FAILED:{source.ref}')
            continue
        sources.append(asdict(RetrievedSource(source.ref,source.revision,source.kind,
                        source.digest,decoded[:max_chars],len(decoded)>max_chars)))
    return {'contract': 'life.context.discovery.v1', 'request_id': request.request_id,
            'project_id': profile.project_id, 'action': 'RECONCILE_PROJECT_STATE',
            'evidence_status': 'VERIFIED_READ' if sources and not errors else
                               'PARTIAL' if sources else 'UNAVAILABLE',
            'sources': sources,'errors':errors,
            'warning': 'Discovery is historical read-only evidence, not verified live checkpoint'}
