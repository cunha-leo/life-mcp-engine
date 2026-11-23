import pytest
from life_mcp.contracts import ProjectStatus
from life_mcp.launchpad_policy import LaunchpadContext, BootstrapAction, launchpad_action


def context(protocol, stage):
    return LaunchpadContext(
        status=ProjectStatus.INTERRUPTED,project_registered=True,
        newness_verified=True,policy_approved=True,checkpoint_verified=True,
        bootstrap_stage=stage,start_full_protocol=protocol
    )


def test_legacy_v15_remains_eleven_stages():
    assert launchpad_action(context("v1.5",11)) is BootstrapAction.RESUME_PARTIAL
    with pytest.raises(ValueError,match="Invalid Start-Full stage"):
        launchpad_action(context("v1.5",12))


def test_extended_v16_admits_e12():
    assert launchpad_action(context("v1.6",12)) is BootstrapAction.RESUME_PARTIAL
    with pytest.raises(ValueError,match="Invalid Start-Full stage"):
        launchpad_action(context("v1.6",13))


def test_unrecognized_protocol_fails_closed():
    with pytest.raises(ValueError,match="Unknown Start-Full protocol"):
        launchpad_action(context("v999",1))


def test_newness_still_requires_proof_and_policy():
    c=LaunchpadContext(status=ProjectStatus.NEW,project_registered=True,
                       newness_verified=False,policy_approved=True,
                       checkpoint_verified=False,start_full_protocol="v1.6")
    assert launchpad_action(c) is BootstrapAction.RESOLVE
