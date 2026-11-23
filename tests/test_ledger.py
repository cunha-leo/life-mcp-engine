from dataclasses import replace
from uuid import uuid4
from unittest.mock import Mock
import pytest

from life_mcp.contracts import ProjectProfile, Operation
from life_mcp.policy import Authorization, AccessDenied, PermissionGuard
from life_mcp.ledger import ActivityLedger, VerifiedActivityContext


def make_context(*, approved=True, server=True, operation=Operation.RECORD_ACTIVITY, mismatch=False):
    actor = uuid4()
    project = ProjectProfile(
        project_id=str(uuid4()), domain="test",
        scope_manifest_ref="test://scope", policy_version="test-v1"
    )
    auth = Authorization(actor_id=str(uuid4()) if mismatch else str(actor),
                         operation=operation, project_id=project.project_id,
                         approved=approved)
    return VerifiedActivityContext(
        project=project, actor_id=actor,
        approved_by_server=server, authorization=auth
    )


@pytest.mark.parametrize("kwargs", [
    {"approved": False}, {"server": False},
    {"operation": Operation.WRITE_DOCUMENT},
    {"mismatch": True}
])
def test_unapproved_activity_never_reaches_database(kwargs):
    store = Mock()
    ledger = ActivityLedger(store)
    with pytest.raises(AccessDenied):
        ledger.record(context=make_context(**kwargs), operation_kind="TEST",
                      event_type="EVENT", request_key="req", idempotency_key="evt")
    store.record_activity.assert_not_called()


def test_explicitly_approved_context_passes_to_internal_store():
    store = Mock()
    store.record_activity.return_value = uuid4()
    context = make_context()
    result = ActivityLedger(store).record(
        context=context, operation_kind="TEST", event_type="RECORDED",
        request_key="req", idempotency_key="evt", payload={"sample": True}
    )
    assert result == store.record_activity.return_value
    kwargs = store.record_activity.call_args.kwargs
    assert kwargs["project_id"] == context.project.project_id or str(kwargs["project_id"]) == context.project.project_id
    assert kwargs["policy_version"] == "test-v1"
    assert kwargs["actor_id"] == context.actor_id


def test_m1_document_writes_still_blocked():
    context = make_context(operation=Operation.WRITE_DOCUMENT)
    with pytest.raises(AccessDenied):
        PermissionGuard().require(context.project, context.authorization)
