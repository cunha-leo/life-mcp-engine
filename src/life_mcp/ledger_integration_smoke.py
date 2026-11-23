"""Controlled M2.2 integration test; requires previously seeded synthetic DB fixtures.

Never execute against real project data. Requires the app role and the
LIFE_DATABASE_URL_FILE Docker Swarm secret. Test records are removed with the
separate administrator cleanup SQL file, regardless of test outcome.
"""
from __future__ import annotations

from uuid import UUID
from .persistence import LifeStore
from .contracts import ProjectProfile, Operation
from .policy import Authorization
from .ledger import ActivityLedger, VerifiedActivityContext


def main() -> None:
    store = LifeStore()
    status = store.status()
    assert status.current_user == "life_mcp_app"
    with store._connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT project_id,domain,scope_manifest_ref,current_policy_version "
                "FROM life.projects WHERE project_key=%s",
                ("__life_m22_smoke_20261122__",),
            )
            project = cur.fetchone()
            cur.execute(
                "SELECT actor_id FROM life.actors WHERE external_ref=%s",
                ("life:m22-smoke-20261122",),
            )
            actor = cur.fetchone()
    if not project or not actor:
        raise RuntimeError("Synthetic test fixtures were not seeded")
    profile = ProjectProfile(
        project_id=str(project[0]), domain=project[1],
        scope_manifest_ref=project[2], policy_version=project[3],
    )
    auth = Authorization(
        actor_id=str(actor[0]), operation=Operation.RECORD_ACTIVITY,
        project_id=profile.project_id, approved=True
    )
    context = VerifiedActivityContext(
        project=profile, actor_id=UUID(str(actor[0])),
        approved_by_server=True, authorization=auth
    )
    ledger = ActivityLedger(store)
    values = dict(
        context=context, operation_kind="M22_INTEGRATION_TEST",
        event_type="M22_SMOKE_RECORDED",
        request_key="m22-smoke-request-20261122",
        idempotency_key="m22-smoke-event-20261122",
        payload={"test_fixture": "m22", "valid": True},
    )
    first = ledger.record(**values)
    second = ledger.record(**values)
    assert first == second, "idempotent replay created a different operation"
    events = store.recent_events(UUID(profile.project_id))
    matches = [e for e in events if e["event_type"] == "M22_SMOKE_RECORDED"]
    assert len(matches) == 1, f"expected one event, got {len(matches)}"
    try:
        ledger.record(**{**values, "payload": {"test_fixture": "altered"}})
    except ValueError as exc:
        assert "collision" in str(exc)
    else:
        raise AssertionError("payload mismatch must fail")
    print("M2.2 OK: authorized insert, duplicate replay, payload collision rejection, readback")


if __name__ == "__main__":
    main()
