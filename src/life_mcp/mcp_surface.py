"""Safe unprivileged LIFE MCP entry surface.

These contracts disclose no personal memory, Drive documents or internal DB
records. Private continuity is only available through authenticated adapters.
"""
from __future__ import annotations

from dataclasses import asdict

from .launchpad_entry import EntryAction, HostCapabilities, parse_entry, present_launchpad
from .start_full_scope import STAGES, PROTOCOL_VERSION

CANONICAL_START_FULL = {
    "version": "v1.6",
    "drive_id": "1KseOhghqZYdBNQ1RPOm-v3evTZTJQ62G",
    "path": "LIFE/00-Core/Start-Full/START_FULL_IA_NOVA_v1.6.md",
    "digest": "6a2835269b3ae94ed9988338fa3a6703ec6c4dff53e9a5d680ac7ad64f244824",
}


def launchpad(*, message: str = "", selected_action: str | None = None) -> dict:
    """Same intent parser for UI selection or free-form natural language."""
    chosen: EntryAction | None = None
    if selected_action:
        try:
            chosen = EntryAction(selected_action)
        except ValueError as exc:
            raise ValueError("Unsupported Launchpad action") from exc
    intent = parse_entry(message=message, selected=chosen)
    # No ChatGPT session-open hook or identity is implied here.
    host = HostCapabilities("chatgpt-mcp", False, False, False, False)
    view = present_launchpad(host)
    return {
        "contract": "life.launchpad.public-entry.v1",
        "intent": intent.action.value,
        "route_source": intent.source,
        "next": "AUTHENTICATED_CONTEXT_ADAPTER_REQUIRED" if
           intent.action in (
               EntryAction.LAST_ACTIVITY, EntryAction.LAST_RECOVERY,
               EntryAction.RESUME, EntryAction.AREA_CONTEXT, EntryAction.SELECTIVE,
               EntryAction.BRANCH, EntryAction.RECONCILE, EntryAction.AUTO
           ) else "PUBLIC_ENTRY_ONLY",
        "view": asdict(view),
        "authenticated": False,
        "source_read_performed": False,
        "start_full_executed": False,
    }


def protocol() -> dict:
    """Published protocol outline, not an E1-E12 execution."""
    if PROTOCOL_VERSION != "v1.6":
        raise RuntimeError("Canonical Start-Full version mismatch")
    return {
        "contract": "life.start-full.protocol.v1.6",
        "canonical": CANONICAL_START_FULL,
        "stages": [asdict(stage) for stage in STAGES],
        "stage_count": len(STAGES),
        "execution_state": "NOT_EXECUTED_BY_THIS_TOOL",
        "checkpoint_writes": False,
    }


def readiness() -> dict:
    """Be precise: public informational tools are not the private LIFE agent."""
    return {
        "contract": "life.mcp.readiness.v2",
        "entry_surface": "AVAILABLE",
        "protocol": "v1.6",
        "natural_language_intents": True,
        "session_auto_open": False,
        "private_workspace_memory": "REQUIRES_AUTHENTICATED_ADAPTER",
        "recovery_content": "REQUIRES_VERIFIED_READ",
        "start_full_executor": "NOT_CONNECTED",
        "production_writes": False,
    }
