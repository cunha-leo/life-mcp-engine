import pytest

from life_mcp.launchpad_entry import (
    EntryAction, HostCapabilities, parse_entry, present_launchpad
)


def test_each_session_presents_choices_without_restarting_context():
    host=HostCapabilities("chatgpt",True,False,False,True)
    a=present_launchpad(host,verified_summary="Retomar UpexFlow do checkpoint anterior.")
    b=present_launchpad(host,verified_summary="Retomar UpexFlow do checkpoint anterior.")
    assert a==b
    assert a.display_mode=="visual"
    assert not a.auto_open_guaranteed  # No confirmed hook on empty ChatGPT chats
    assert a.free_message_enabled and not a.free_message_required
    assert not a.start_full_executed and not a.state_reinitialized
    assert {"LAST_ACTIVITY","LAST_RECOVERY","START_FULL","AREA_CONTEXT","RESUME"} <= {
        choice["action"] for choice in a.choices
    }


@pytest.mark.parametrize("message,expected", [
    ("Traz as últimas coisas que a gente fez",EntryAction.LAST_ACTIVITY),
    ("Traz o retorno das últimas coisas",EntryAction.LAST_ACTIVITY),
    ("Onde paramos?",EntryAction.LAST_ACTIVITY),
    ("Traz o resumo da última conversa",EntryAction.LAST_ACTIVITY),
    ("Vamos continuar a partir dele",EntryAction.RESUME),
    ("Leia o último pacote R",EntryAction.LAST_RECOVERY),
    ("Leia o R15",EntryAction.LAST_RECOVERY),
    ("Leia o último Recovery",EntryAction.LAST_RECOVERY),
    ("Faz um Start-Full",EntryAction.START_FULL),
    ("Startful",EntryAction.START_FULL),
    ("Quero o contexto de uma área específica",EntryAction.AREA_CONTEXT),
    ("Reconciliar divergências",EntryAction.RECONCILE),
    ("Quero pensar sobre ideias novas",EntryAction.FREE_MESSAGE),
])
def test_natural_language(message,expected):
    result=parse_entry(message=message)
    assert result.action==expected
    assert not result.should_execute_start_full


def test_ui_and_natural_language_share_action():
    assert parse_entry(selected=EntryAction.LAST_RECOVERY).action == parse_entry(
        message="Leia o último pacote R"
    ).action


def test_ambiguous_area_does_not_guess_workspace():
    assert parse_entry(message="Contexto da área específica").requires_resolution
    assert not parse_entry(message="Contexto da área específica",
                           workspace_hint="knowledge.exploration.systems").requires_resolution


def test_missing_host_hook_does_not_claim_automatic_ui():
    host=HostCapabilities("claude-cli",False,False,False,False)
    view=present_launchpad(host)
    assert view.display_mode=="text_fallback" and not view.auto_open_guaranteed


def test_invalid_selection_does_not_bypass_policy():
    with pytest.raises(ValueError):
        parse_entry(message="",selected="START_FULL")


def test_conversation_not_required_as_form_submission():
    assert parse_entry(message="").action==EntryAction.AUTO
    assert parse_entry(message="Quero falar sobre matemática").action==EntryAction.FREE_MESSAGE
