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
def test_secret_file_takes_priority_over_environment(monkeypatch, tmp_path):
    from life_mcp.persistence import LifeStore
    secret = tmp_path / "dsn"
    secret.write_text("postgresql://life_mcp_app:pass@db/life_mcp_db\n", encoding="utf-8")
    monkeypatch.setenv("LIFE_DATABASE_URL", "wrong")
    monkeypatch.setenv("LIFE_DATABASE_URL_FILE", str(secret))
    assert LifeStore()._connection_string() == "postgresql://life_mcp_app:pass@db/life_mcp_db"

def test_missing_secret_does_not_leak_path(monkeypatch):
    from life_mcp.persistence import LifeStore, PersistenceUnavailable
    monkeypatch.setenv("LIFE_DATABASE_URL_FILE", "/not/there/secret")
    with pytest.raises(PersistenceUnavailable, match="secret file unavailable"):
        LifeStore()._connection_string()
