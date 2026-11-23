"""Single provider-neutral Continuity entrypoint for verified adapters.

The caller supplies a trusted repository and an identity attestation minted
server-side; request JSON cannot override that attestation. There are no
background jobs, writes, Start-Full or implicit provider session reads.
"""
from __future__ import annotations

from .continuity_runtime import Request
from .continuity_service import (TrustedAccess, CanonicalRepository,
                                  build_context_bundle)
from .discovery_service import discover_context


def prepare_continuity(request: Request, access: TrustedAccess,
                       repository: CanonicalRepository, *,
                       source_limit: int = 8, max_chars_per_source: int = 1600,
                       max_total_chars: int = 8000) -> dict:
    """Return verified context or limited recovery evidence in one call."""
    if request.actor_id != access.actor_id or request.adapter_id != access.adapter_id:
        raise PermissionError("Request does not match authenticated adapter")
    if not 1 <= source_limit <= 20:
        raise ValueError("Invalid source limit")
    initial = build_context_bundle(
        request, access, repository,
        max_chars_per_source=max_chars_per_source,
        max_total_chars=max_total_chars,
    )
    plan=initial.plan
    # Unknown project is not known-new: never run E1-E11 from this API.
    if plan['status']=='UNKNOWN' and plan['project_id'] is not None:
        discovery=discover_context(
            request,access,repository,max_sources=min(source_limit,10),
            max_chars=min(max_chars_per_source,10000),
        )
        return {
            'contract':'life.continuity.response.v1',
            'request_id':request.request_id,
            'project_id':plan['project_id'],
            'mode':'DISCOVERY',
            'action':discovery['action'],
            'evidence_status':discovery['evidence_status'],
            'sources':discovery['sources'],
            'errors':discovery['errors'],
            'state_verified':False,
            'next':'RECONCILE_PROJECT_STATE_WITH_EVIDENCE',
            'warning':'No trusted project state: no resume or Start-Full was executed',
        }
    return {
        'contract':'life.continuity.response.v1',
        'request_id':request.request_id,
        'project_id':initial.project_id,
        'mode':'CONTINUITY' if plan['status'] != 'UNKNOWN' else 'UNRESOLVED',
        'action':initial.action,
        'evidence_status':initial.evidence_status,
        'sources':[{'ref':s.ref,'revision':s.revision,'kind':s.kind,
                    'digest':s.digest,'text':s.text,'truncated':s.truncated}
                   for s in initial.selected],
        'errors':list(initial.errors),
        'state_verified':False,
        'next':plan['next'],
        'warning':'Read-only context preparation, not execution/recording of project activity',
    }
