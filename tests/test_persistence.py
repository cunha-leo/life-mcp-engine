from __future__ import annotations

import pytest

from life_mcp.persistence import LifeStore, PersistenceUnavailable


def test_connection_config_required(monkeypatch):
    monkeypatch.delenv("LIFE_DATABASE_URL", raising=False)
    with pytest.raises(PersistenceUnavailable, match="LIFE_DATABASE_URL"):
        LifeStore().status()


def test_recent_events_limit_checked_before_connection():
    store = LifeStore("")
    with pytest.raises(ValueError, match="limit"):
        store.recent_events(None, limit=101)


def test_record_activity_rejects_blank_keys_before_connection():
    store = LifeStore("")
    with pytest.raises(ValueError, match="mandatory"):
        store.record_activity(project_id=None, operation_kind="", event_type="X",
                              request_key="request", idempotency_key="event")
    with pytest.raises(ValueError, match="mandatory"):
        store.record_activity(project_id=None, operation_kind="ACTION", event_type="X",
                              request_key=" ", idempotency_key="event")
