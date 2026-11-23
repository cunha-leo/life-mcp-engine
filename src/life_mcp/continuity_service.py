"""Read-only, provider-neutral LIFE context assembly (R13/M2.7).

Trusted host adapters must authenticate actors and provide authorized source
repositories. This module does not read provider private chats on its own.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from hashlib import sha256
from typing import Protocol

from .contracts import ProjectProfile, ProjectState
from .continuity_runtime import Request, Source, build_plan


@dataclass(frozen=True)
class TrustedAccess:
    """Construct ONLY after adapter-side identity and project validation."""
    actor_id: str
    authorized_projects: frozenset[str]
    adapter_id: str


@dataclass(frozen=True)
class RetrievedSource:
    ref: str
    revision: str
    kind: str
    digest: str
    text: str
    truncated: bool


class CanonicalRepository(Protocol):
    def resolve_project(self, project_id: str | None, access: TrustedAccess) -> tuple[ProjectProfile, ProjectState] | None: ...
    def list_sources(self, project_id: str, access: TrustedAccess) -> tuple[Source, ...]: ...
    def read_source(self, ref: str, revision: str, access: TrustedAccess) -> bytes: ...


@dataclass(frozen=True)
class ContextBundle:
    contract: str
    request_id: str
    adapter_id: str
    project_id: str | None
    action: str
    evidence_status: str
    selected: tuple[RetrievedSource, ...]
    errors: tuple[str, ...]
    plan: dict

    def to_dict(self) -> dict:
        return asdict(self)


def build_context_bundle(request: Request, access: TrustedAccess,
                         repository: CanonicalRepository, *,
                         max_chars_per_source: int = 1600,
                         max_total_chars: int = 8000) -> ContextBundle:
    """Resolve, route and fetch revision-verified context; no side effects.

    This is not an unauthenticated HTTP/MCP endpoint. Auth, permissions and
    repository scoping must be enforced by the trusted hosting adapter.
    """
    if request.adapter_id != access.adapter_id or request.actor_id != access.actor_id:
        raise PermissionError("Authenticated caller and request mismatch")
    if not 128 <= max_chars_per_source <= 10000 or not 128 <= max_total_chars <= 50000:
        raise ValueError("Invalid response budgets")
    project = repository.resolve_project(request.project_id, access)
    profile, state = project if project is not None else (None, None)
    sources = repository.list_sources(profile.project_id, access) if profile is not None and profile.project_id in access.authorized_projects else ()
    plan = build_plan(request, verified_actor=access.actor_id,
                      allowed_projects=access.authorized_projects,
                      profile=profile, state=state, sources=sources)
    results: list[RetrievedSource] = []
    failures: list[str] = []
    remaining = max_total_chars
    for record in plan['sources']:
        if remaining <= 0:
            failures.append("CONTEXT_BUDGET_EXHAUSTED")
            break
        if not record['digest']:
            failures.append(f"UNVERIFIABLE_DIGEST:{record['ref']}")
            continue
        try:
            payload = repository.read_source(record['ref'], record['revision'], access)
            if sha256(payload).hexdigest() != record['digest']:
                failures.append(f"SOURCE_REVISION_OR_DIGEST_MISMATCH:{record['ref']}")
                continue
            decoded = payload.decode('utf-8')
        except (OSError, UnicodeError, ValueError, PermissionError):
            failures.append(f"SOURCE_READ_FAILED:{record['ref']}")
            continue
        cap = min(max_chars_per_source, remaining)
        results.append(RetrievedSource(record['ref'], record['revision'],
                                       record['kind'], record['digest'],
                                       decoded[:cap], len(decoded) > cap))
        remaining -= cap
    status = ('VERIFIED_READ' if results and not failures else
              'PARTIAL' if results else 'UNAVAILABLE')
    return ContextBundle('life.context.bundle.v1', request.request_id,
                         access.adapter_id, plan['project_id'], plan['action'],
                         status, tuple(results), tuple(failures), plan)
