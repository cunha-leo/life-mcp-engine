import pytest

from life_mcp.start_full_scope import (
    BASE_STAGE_COUNT, INCIDENT_FLOW, LATEST_STAGE, PROTOCOL_VERSION,
    STAGES, OperationalPointer, incident_plan, operational_e12_map, stage,
)


def test_existing_start_full_stages_are_stable():
    assert BASE_STAGE_COUNT == 11
    assert tuple(s.number for s in STAGES) == tuple(range(1, 13))
    assert stage(1).label == "Base LIFE"
    assert stage(11).label == "Automation / Biblioteca"
    assert stage(12).label == "Topologia Operacional, Recovery e Sustentacao"
    assert LATEST_STAGE == 12


def test_stage_cannot_be_invented():
    with pytest.raises(ValueError):
        stage(13)
    with pytest.raises(ValueError):
        stage(0)


def test_e12_finds_recovery_registry_tooling_and_live_operations():
    names = ("registry","recovery_start","recovery_manifest","tooling",
             "github","n8n","postgres","vps")
    pointers = tuple(OperationalPointer(name, f"ref:{name}", name, "verified")
                     for name in names)
    result = operational_e12_map(pointers=pointers)
    assert result["ready"]
    assert result["stage"] == "E12"
    assert not result["diagnosis_run"] and not result["production_change_performed"]


def test_e12_does_not_fake_operational_readiness():
    result=operational_e12_map(pointers=(
        OperationalPointer("registry","id-registry","mapping","verified"),
        OperationalPointer("recovery_manifest","id-r","recovery","stale"),
    ))
    assert not result["ready"]
    assert "tooling" in result["missing"]
    assert "recovery_manifest" in result["unverified"]


def test_incident_requires_real_scope_and_does_not_run_commands():
    p=incident_plan(incident="Chat cannot query Recovery",
                    authorized_surfaces=frozenset({"n8n","postgres","recovery"}))
    assert p["read_only"] and not p["production_change_performed"]
    assert "COMPARE_EXPECTED_AND_OBSERVED" in p["steps"]
    assert "AUTHORIZE_WRITE_AND_VERIFY_BACKUP_IF_REQUIRED" in p["steps"]


def test_unrecognized_surfaces_fail_closed():
    with pytest.raises(PermissionError):
        incident_plan(incident="test",authorized_surfaces=frozenset({"foreign-host"}))
