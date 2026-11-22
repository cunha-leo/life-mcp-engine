"""Selective routing of source references; no external reads in M1."""
from .contracts import ContextPackage, Operation, ProjectProfile
from .policy import Authorization, PermissionGuard


def select_sources(profile: ProjectProfile, actor_id: str, requested_refs: tuple[str, ...],
                   guard: PermissionGuard | None = None) -> ContextPackage:
    policy = guard or PermissionGuard()
    selected: list[str] = []
    for ref in requested_refs:
        policy.require(profile, Authorization(actor_id=actor_id, operation=Operation.READ_CONTEXT,
                                             project_id=profile.project_id, resource_ref=ref))
        if ref not in selected:
            selected.append(ref)
    return ContextPackage(project_id=profile.project_id, selected_refs=tuple(selected),
                          source_fingerprint=None)
