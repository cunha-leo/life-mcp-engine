"""LIFE workspace routing with canonical Drive IDs (2026-11-23 verified).

This is a *resolver*, not authority to create folders or grant access.
Live Registry/Drive metadata must confirm mappings before any writes.
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum


class RouteDecision(str, Enum):
    EXISTING = "EXISTING"
    PROPOSE_CHILD = "PROPOSE_CHILD"
    NEEDS_CHOICE = "NEEDS_CHOICE"


@dataclass(frozen=True)
class WorkspaceRoot:
    key: str
    drive_id: str
    logical_path: str


ROOTS = {
    "automation": WorkspaceRoot("automation", "1ApCyII7gANBYjCLtvLYhACV8CAa3xx-_", "LIFE/03-Knowledge/Exploration/Automation"),
    "systems": WorkspaceRoot("systems", "1BJ6CPsMdLJqGcpEtjqEBbV0rTlPxgRPX", "LIFE/03-Knowledge/Exploration/Systems"),
    "mkd": WorkspaceRoot("mkd", "1vIXq5CvL1Avfsbk7E_wzLhg-ERymioVA", "LIFE/03-Knowledge/Exploration/MKD"),
    "courses": WorkspaceRoot("courses", "1T31AdDoxOfWfk43rPJSmUroKZqf8mgqs", "LIFE/03-Knowledge/Courses"),
    "formal": WorkspaceRoot("formal", "1v1sfEqFofVGMrAMipsO1kD42pnHu1z6Q", "LIFE/03-Knowledge/Formal-Education"),
    "personal": WorkspaceRoot("personal", "1hubrPB1dz9sNEaqczwN6NhmTF0JuS-HR", "LIFE/01-Personal/Personal-Projects"),
    "ventures_projects": WorkspaceRoot("ventures_projects", "1LcF-IuGcBaFvw8QTvM15TuIz5VtI681j", "LIFE/04-Ventures/UpexFlow/Projects"),
    "ventures_products": WorkspaceRoot("ventures_products", "1XYEtMXOEwHt9C891T7rzEunYawUeKGwD", "LIFE/04-Ventures/UpexFlow/Products"),
}
EXISTING_WORKSPACES = {
    "mda": ("automation", "1C_p8ODR01f54Sh_3CByciWXPK9ylRZIi", "01-MDA-Luciana Papini"),
    "automatiklabs": ("automation", "1MoBu2f5jpVbbh2ZDtFXBHRQrkY3e4Fa1", "02-AutomatikLabs-Rafael Melgaço"),
    "pixel": ("automation", "1HiaZCBvzmvCf4T8hFoJLGVxO77Dc_0xI", "03-Comunidade Pixel"),
    "automation_library": ("automation", "1UvNqI4_ZKw19AImLiLUM6tn_tCEYZMsk", "04-Biblioteca"),
    "saas_comunidade_a": ("systems", "1l1gvGh-Sqr2wEcGBlCdTnFvyicBEiP_y", "SaaS-Comunidade A"),
}


@dataclass(frozen=True)
class WorkspaceRoute:
    decision: RouteDecision
    root: WorkspaceRoot | None
    folder_id: str | None
    parent_id: str | None
    proposed_name: str | None
    reason: str
    requires_confirmation: bool


def route_workspace(*, domain: str | None = None, workspace_key: str | None = None,
                    new_name: str | None = None, authorized_roots: frozenset[str]) -> WorkspaceRoute:
    """Route only trusted domain labels; do not infer project from chat keywords.

    Domain labels are the result of classification with user confirmation where
    ambiguous. allowed roots are injected by a trusted adapter, not model text.
    """
    if workspace_key in EXISTING_WORKSPACES:
        root_key, folder_id, name = EXISTING_WORKSPACES[workspace_key]
        root = ROOTS[root_key]
        if root_key not in authorized_roots:
            raise PermissionError("Workspace outside authorized roots")
        return WorkspaceRoute(RouteDecision.EXISTING, root, folder_id, root.drive_id,
                              None, f"Existing canonical workspace: {name}", False)
    if not domain or domain not in ROOTS:
        return WorkspaceRoute(RouteDecision.NEEDS_CHOICE, None, None, None, None,
                              "Choose among canonical areas; no folder creation", True)
    if domain not in authorized_roots:
        raise PermissionError("Root outside authorization")
    root = ROOTS[domain]
    if not new_name:
        return WorkspaceRoute(RouteDecision.EXISTING, root, root.drive_id, None, None,
                              "Existing canonical category", False)
    name = new_name.strip()
    if (not 1 <= len(name) <= 100 or name in (".", "..")
            or any(c in name for c in "\\/\r\n") or name.startswith(".")):
        raise ValueError("Unsafe or empty workspace name")
    return WorkspaceRoute(RouteDecision.PROPOSE_CHILD, root, None, root.drive_id, name,
                          "Proposed child of existing canonical area; no write performed", True)
