import pytest

from life_mcp.mcp_surface import launchpad, protocol, readiness


def test_launchpad_free_text_and_button_share_router():
    text=launchpad(message="Leia o último Recovery")
    click=launchpad(selected_action="LAST_RECOVERY")
    assert text["intent"]==click["intent"]=="LAST_RECOVERY"
    assert text["next"]=="AUTHENTICATED_CONTEXT_ADAPTER_REQUIRED"
    assert not text["authenticated"] and not text["source_read_performed"]
    assert text["view"]["free_message_enabled"]
    assert not text["view"]["auto_open_guaranteed"]


def test_launchpad_does_not_initialize_start_full():
    result=launchpad(message="Start-Full")
    assert result["intent"]=="START_FULL"
    assert not result["start_full_executed"]


def test_unsupported_selection_rejected():
    with pytest.raises(ValueError):
        launchpad(selected_action="DROP_DATABASE")


def test_canonical_e12_protocol():
    result=protocol()
    assert result["canonical"]["version"]=="v1.6"
    assert len(result["stages"])==12
    assert result["stages"][-1]["number"]==12
    assert not result["checkpoint_writes"]


def test_readiness_does_not_claim_auth_or_auto_open():
    result=readiness()
    assert result["session_auto_open"] is False
    assert result["private_workspace_memory"]=="REQUIRES_AUTHENTICATED_ADAPTER"
