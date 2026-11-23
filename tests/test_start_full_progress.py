import pytest
from life_mcp.start_full_progress import (
    StartFullRun, VerifiedStage, checkpoint_digest, legacy_upgrade_plan
)


def base(version="v1.6", execution="trusted-execution", adapter="chatgpt"):
    return StartFullRun(execution, adapter, "life.core", version, "sources@2026")


def record(run, stage, source_refs=("drive:abc",)):
    digest = checkpoint_digest(execution_id=run.execution_id, stage=stage,
                               source_refs=source_refs, content=b"verified complete")
    receipt = VerifiedStage(stage, run.execution_id, run.adapter_id,
                            run.workspace_key, run.source_fingerprint,
                            source_refs, f"PROGRESSO_E{stage}_1.md", digest)
    return run.record(receipt)


def test_v16_e11_is_not_falsely_complete():
    run = base()
    for number in range(1, 12):
        run = record(run, number)
    assert run.completed_stage == 11
    assert run.next_stage == 12
    assert not run.completed
    run = record(run, 12)
    assert run.completed and run.next_stage is None
    assert run.resume_from(trusted_execution_id=run.execution_id,
                           trusted_adapter_id=run.adapter_id,
                           trusted_workspace_key=run.workspace_key,
                           current_source_fingerprint=run.source_fingerprint)["action"] == "RESUME_CONTEXT"


def test_legacy_v15_completes_e11_without_fabricating_e12():
    run = base("v1.5")
    for n in range(1, 12):
        run = record(run, n)
    assert run.completed
    assert legacy_upgrade_plan(run, standing_policy_approved=False)["status"] == "NEEDS_APPROVAL"
    p = legacy_upgrade_plan(run, standing_policy_approved=True)
    assert p["e12_verified"] is False
    with pytest.raises(ValueError):
        record(run, 12)


def test_idempotency_and_immutable_conflicts():
    run=base()
    one=record(run,1)
    assert one.record(one.stages[0]) == one
    with pytest.raises(ValueError,match="skip"):
        record(one,3)
    with pytest.raises(ValueError,match="Conflicting"):
        new=VerifiedStage(1,one.execution_id,one.adapter_id,one.workspace_key,
                          one.source_fingerprint,("drive:changed",),"PROGRESSO_E1_NEW.md","a"*64)
        one.record(new)


def test_cannot_resume_another_ia_or_execution():
    run=record(base(),1)
    with pytest.raises(PermissionError):
        run.resume_from(trusted_execution_id="other",
                        trusted_adapter_id="chatgpt",
                        trusted_workspace_key="life.core",
                        current_source_fingerprint="sources@2026")
    with pytest.raises(PermissionError):
        run.resume_from(trusted_execution_id=run.execution_id,
                        trusted_adapter_id="claude",
                        trusted_workspace_key="life.core",
                        current_source_fingerprint="sources@2026")
    assert run.resume_from(trusted_execution_id=run.execution_id,
                           trusted_adapter_id=run.adapter_id,
                           trusted_workspace_key=run.workspace_key,
                           current_source_fingerprint="changed")["status"] == "STALE"


def test_partial_sources_cannot_be_marked_completed():
    with pytest.raises(ValueError,match="not fully verifiable"):
        VerifiedStage(12,"run","agent","life.core","snap",("drive:1",),
                      "E12-progress.md","0"*64,("postgres",))
