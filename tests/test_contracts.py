import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from life_mcp.contracts import (ActivityEvent, Operation, ProjectProfile, ProjectState,
                                ProjectStatus, ResultStatus, RuntimeIdentity)
from life_mcp.policy import AccessDenied, Authorization, PermissionGuard
from life_mcp.lifecycle import transition
from life_mcp.router import select_sources


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.profile = ProjectProfile("life-test", "LIFE/03-Knowledge",
                                      "scope-v1", "policy-v1",
                                      ("allowed.md",), ("secret.md",))
        self.guard = PermissionGuard()

    def test_allowed_read(self):
        self.guard.require(self.profile, Authorization("user", Operation.READ_CONTEXT,
                                                       "life-test", "allowed.md"))

    def test_denied_reference(self):
        with self.assertRaises(AccessDenied):
            self.guard.require(self.profile, Authorization("user", Operation.READ_CONTEXT,
                                                           "life-test", "secret.md"))

    def test_missing_scope(self):
        with self.assertRaises(AccessDenied):
            self.guard.require(self.profile, Authorization("user", Operation.READ_CONTEXT,
                                                           "life-test", "other.md"))

    def test_cross_project_denied(self):
        with self.assertRaises(AccessDenied):
            self.guard.require(self.profile, Authorization("user", Operation.READ_STATUS,
                                                           "another-project"))

    def test_writes_not_enabled_even_when_approved(self):
        with self.assertRaises(AccessDenied):
            self.guard.require(self.profile, Authorization("user", Operation.WRITE_DOCUMENT,
                                                           "life-test", "allowed.md", True))

    def test_start_full_not_enabled(self):
        with self.assertRaises(AccessDenied):
            self.guard.require(self.profile, Authorization("user", Operation.START_FULL,
                                                           "life-test", approved=True))

    def test_unknown_not_new_without_evidence(self):
        with self.assertRaises(ValueError):
            transition(ProjectState("life-test"), ProjectStatus.NEW)

    def test_state_transition_revision(self):
        state = transition(ProjectState("life-test"), ProjectStatus.NEW, verified=True)
        state = transition(state, ProjectStatus.IN_PROGRESS)
        self.assertEqual(state.revision, 2)

    def test_completed_requires_evidence(self):
        state = transition(ProjectState("life-test"), ProjectStatus.NEW, verified=True)
        state = transition(state, ProjectStatus.IN_PROGRESS)
        with self.assertRaises(ValueError):
            transition(state, ProjectStatus.COMPLETED)
        done = transition(state, ProjectStatus.COMPLETED, verified=True, bootstrap_execution_id="exec-1")
        self.assertEqual(done.state, ProjectStatus.COMPLETED)

    def test_router_deduplicates_and_denies(self):
        p = select_sources(self.profile, "user", ("allowed.md", "allowed.md"))
        self.assertEqual(p.selected_refs, ("allowed.md",))
        with self.assertRaises(AccessDenied):
            select_sources(self.profile, "user", ("allowed.md", "secret.md"))

    def test_validated_event_requires_evidence(self):
        actor = RuntimeIdentity("chat", "run-1", surface="chat")
        fields = dict(event_id="evt-1", idempotency_key="idem-1", project_id="life-test",
                      execution_id="run-1", operation="checkpoint", actor=actor,
                      recorded_at=datetime.now(timezone.utc))
        with self.assertRaises(ValueError):
            ActivityEvent(status=ResultStatus.VALIDATED, **fields)
        ev = ActivityEvent(status=ResultStatus.VALIDATED, evidence_refs=("sha:abc",), **fields)
        self.assertEqual(ev.actor.surface, "chat")


if __name__ == "__main__":
    unittest.main()
