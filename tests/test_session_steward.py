from datetime import datetime,timezone
import pytest

from life_mcp.session_steward import (SessionEvent,SqliteSessionJournal,
                                      StewardUpdate,apply_steward_update)


class FakeDocuments:
    def __init__(self):
        self.rev="rev1"
        self.body=b"old"
        self.calls=0
        self.tamper=False

    def revision(self,file_id):
        assert file_id=="handoff"
        return self.rev

    def write_if_revision(self,*,file_id,expected_revision,contents,idempotency_key):
        assert expected_revision==self.rev
        self.calls+=1
        self.rev="rev2"
        self.body=contents
        return self.rev

    def read_file(self,file_id):
        return b"tampered" if self.tamper else self.body


def test_cross_agent_session_events_recover(tmp_path):
    db=str(tmp_path/"events.db")
    first=SqliteSessionJournal(db)
    e=SessionEvent("event1","mca","chat-1","chatgpt","lesson",
                   {"lesson":"05","progress":"studied"},
                   "2026-11-23T13:00:00+00:00",("drive-infographic",))
    first.append(e,authorized_workspaces=frozenset({"mca"}))
    first.append(e,authorized_workspaces=frozenset({"mca"}))
    other=SqliteSessionJournal(db)
    other.append(SessionEvent("event2","mca","claude-2","claude","question",
                             {"lesson":"05","topic":"n8n"},
                             "2026-11-24T13:00:00+00:00"),
                 authorized_workspaces=frozenset({"mca"}))
    events=other.recent(authorized_workspaces=frozenset({"mca"}),workspace_id="mca")
    assert [e.adapter_id for e in events]==["claude","chatgpt"]
    assert events[1].evidence_refs==("drive-infographic",)


def test_event_conflict_denied(tmp_path):
    store=SqliteSessionJournal(str(tmp_path/"events.db"))
    a=SessionEvent("id","mca","s","gpt","note",{"text":"one"},"2026-11-23T13:00:00Z")
    b=SessionEvent("id","mca","s","gpt","note",{"text":"two"},"2026-11-23T13:00:00Z")
    store.append(a,authorized_workspaces=frozenset({"mca"}))
    with pytest.raises(ValueError,match="collision"):
        store.append(b,authorized_workspaces=frozenset({"mca"}))


def test_steward_updates_handoff_after_revision_check():
    docs=FakeDocuments()
    req=StewardUpdate("mca","handoff","rev1",b"new handoff","class ended","key1")
    result=apply_steward_update(
        update=req,documents=docs,authorized_workspaces=frozenset({"mca"}),
        authorized_document_ids=frozenset({"handoff"}),standing_write_policy=True)
    assert result["status"]=="VERIFIED" and docs.calls==1


def test_steward_conflict_without_overwrite():
    docs=FakeDocuments()
    req=StewardUpdate("mca","handoff","rev0",b"new","class ended","key1")
    result=apply_steward_update(
        update=req,documents=docs,authorized_workspaces=frozenset({"mca"}),
        authorized_document_ids=frozenset({"handoff"}),standing_write_policy=True)
    assert result["status"]=="CONFLICT" and docs.calls==0


def test_steward_requires_trusted_write_policy():
    docs=FakeDocuments()
    req=StewardUpdate("mca","handoff","rev1",b"new","class ended","key1")
    with pytest.raises(PermissionError):
        apply_steward_update(
            update=req,documents=docs,authorized_workspaces=frozenset({"mca"}),
            authorized_document_ids=frozenset({"handoff"}),standing_write_policy=False)
    assert docs.calls==0
