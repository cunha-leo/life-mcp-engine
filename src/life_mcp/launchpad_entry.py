"""LIFE Launchpad: per-session entry and free-text alternative.

R15 carries the approved R2 behavior: display Launchpad whenever LIFE activates
in a new supported session, NOT re-run Start-Full. A host without an on-open
hook can present it only on the first observed invocation; no auto-open claim.
The host's authenticated adapter, not the LLM, decides workspace permissions.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
import unicodedata


class EntryAction(str, Enum):
    AUTO = "AUTO"
    LAST_ACTIVITY = "LAST_ACTIVITY"
    LAST_RECOVERY = "LAST_RECOVERY"
    AREA_CONTEXT = "AREA_CONTEXT"
    START_FULL = "START_FULL"
    RESUME = "RESUME"
    SELECTIVE = "SELECTIVE"
    BRANCH = "BRANCH"
    RECONCILE = "RECONCILE"
    STATUS = "STATUS"
    FREE_MESSAGE = "FREE_MESSAGE"


CHOICES: tuple[tuple[EntryAction, str, str], ...] = (
    (EntryAction.AUTO, "Automático", "Resolver contexto e recomendar o próximo passo"),
    (EntryAction.LAST_ACTIVITY, "Onde paramos", "Resumo breve da última atividade verificada"),
    (EntryAction.LAST_RECOVERY, "Último Recovery", "Localizar o pacote R mais recente e seu handoff"),
    (EntryAction.AREA_CONTEXT, "Uma área", "Recuperar contexto de um workspace específico"),
    (EntryAction.RESUME, "Continuar", "Retomar o último estado verificado sem Start-Full repetido"),
    (EntryAction.START_FULL, "Start-Full", "E1–E12 somente quando aplicável e autorizado"),
    (EntryAction.SELECTIVE, "Contexto seletivo", "Buscar apenas fontes relevantes à tarefa"),
    (EntryAction.BRANCH, "Novo caminho", "Propor bifurcação sem destruir o contexto anterior"),
    (EntryAction.RECONCILE, "Reconciliar", "Verificar divergências, documentos e checkpoints"),
    (EntryAction.STATUS, "Estado", "Conferir estado e origem das evidências"),
)


@dataclass(frozen=True)
class HostCapabilities:
    adapter_id: str
    supports_visual_ui: bool
    supports_session_open_hook: bool
    supports_conversation_read: bool
    supports_session_id: bool

    def __post_init__(self):
        if not self.adapter_id.strip():
            raise ValueError("Authenticated adapter ID is required")


@dataclass(frozen=True)
class LaunchpadView:
    contract: str
    host: str
    display_mode: str
    auto_open_guaranteed: bool
    compact_summary: str
    choices: tuple[dict, ...]
    free_message_enabled: bool
    free_message_required: bool
    state_reinitialized: bool
    start_full_executed: bool


def present_launchpad(capabilities: HostCapabilities, *,
                      verified_summary: str | None = None) -> LaunchpadView:
    """May be invoked each session; it does not mutate Project State."""
    summary = (verified_summary or "Contexto ainda não verificado; escolha uma ação ou escreva normalmente.").strip()
    if len(summary)>360:
        summary=summary[:357] + "..."
    return LaunchpadView(
        contract="life.launchpad.view.v1",
        host=capabilities.adapter_id,
        display_mode="visual" if capabilities.supports_visual_ui else "text_fallback",
        auto_open_guaranteed=capabilities.supports_session_open_hook,
        compact_summary=summary,
        choices=tuple({"action":a.value,"label":label,"description":desc}
                      for a,label,desc in CHOICES),
        free_message_enabled=True,
        free_message_required=False,
        state_reinitialized=False,
        start_full_executed=False,
    )


def normalize(message: str) -> str:
    plain=unicodedata.normalize("NFKD",message.casefold())
    plain="".join(c for c in plain if not unicodedata.combining(c))
    return re.sub(r"\s+"," ",plain).strip()


@dataclass(frozen=True)
class IntentResult:
    contract: str
    action: EntryAction
    source: str
    raw_message: str
    workspace_hint: str | None
    requires_resolution: bool
    should_execute_start_full: bool


def parse_entry(*, message: str = "", selected: EntryAction | None = None,
                workspace_hint: str | None = None) -> IntentResult:
    """Both UI choices and natural language lead into the SAME state machine.

    This function is a router, not an executor or authority for writes.
    """
    if selected is not None and not isinstance(selected,EntryAction):
        raise ValueError("Invalid Launchpad selection")
    if not isinstance(message,str) or len(message)>10000:
        raise ValueError("Message exceeds accepted input length")
    raw=message.strip()
    s=normalize(raw)
    if selected is not None:
        action=selected
        source="launchpad_ui"
    elif not s:
        action=EntryAction.AUTO
        source="session_default"
    elif re.search(r"\b(start[ -]?full|startful|e1\s*[-–]\s*e1[12])\b",s):
        action=EntryAction.START_FULL
        source="natural_language"
    elif re.search(r"\b(ultimo|mais recente|novo)\s+(pacote\s+)?(recovery|r\d*)\b",s) or re.search(r"\b(ler|leia|abra|busque)\s+(o\s+)?(r\d+)\b",s):
        action=EntryAction.LAST_RECOVERY
        source="natural_language"
    elif re.search(r"\b(onde paramos|onde a gente parou|o que fizemos por ultimo|ultimas atividades|ultimas coisas|ultima conversa|ultimo momento|retorno das ultimas|resumo do que (fizemos|foi feito)|o que fizemos antes)\b",s):
        action=EntryAction.LAST_ACTIVITY
        source="natural_language"
    elif re.search(r"\b(retomar|continuar|continuemos|de onde paramos)\b",s):
        action=EntryAction.RESUME
        source="natural_language"
    elif re.search(r"\b(reconciliar|sincronizar estado|verificar divergencias)\b",s):
        action=EntryAction.RECONCILE
        source="natural_language"
    elif re.search(r"\b(status|estado do life|estado atual do projeto)\b",s):
        action=EntryAction.STATUS
        source="natural_language"
    elif re.search(r"\b(area especifica|contexto da area|contexto do curso|contexto do projeto)\b",s):
        action=EntryAction.AREA_CONTEXT
        source="natural_language"
    else:
        action=EntryAction.FREE_MESSAGE
        source="natural_language"
    return IntentResult("life.launchpad.intent.v1",action,source,raw,workspace_hint,
                        action is EntryAction.AREA_CONTEXT and not workspace_hint,
                        False)
