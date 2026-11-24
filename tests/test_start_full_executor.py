"""Offline contract tests: no Drive writes, no production DB, no fabricated receipts."""
from dataclasses import replace
from uuid import UUID
import pytest

from life_mcp.start_full_executor import Source, ReadEvidence, execute, fingerprint
from life_mcp.workspace_continuity_store import WorkspaceGrant


WORKSPACE = "core.registry"
EXECUTION = "trusted-exec-001"


def sources():
    return tuple(Source(i, WORKSPACE, f"drive:document-{i}", "v1", "a" * 64)
                 for i in range(1, 13))


def authorized(write=True):
    return WorkspaceGrant("authenticated-actor", "trusted-adapter",
                          frozenset({WORKSPACE}), write)


class FakePorts:
    def __init__(self):
        self.sources = sources()
        self.checkpoints = {}
        self.reads = []
        self.fail_stage = None
        self.incomplete_stage = None
        self.visual_stage = None
        self.checkpoint_corrupt = False

    def manifest(self, grant):
        return self.sources

    def create_or_verify_folder(self, execution_id, grant):
        return "drive-folder-exclusive-001"

    def read(self, source):
        self.reads.append(source.stage)
        if self.fail_stage == source.stage:
            raise IOError("source unavailable")
        return ReadEvidence(source.ref, source.revision, source.digest,
                            source.stage != self.incomplete_stage,
                            source.stage != self.visual_stage,
                            f"Verified content and visual evidence for {source.ref}")

    def create_checkpoint(self, folder, name, content):
        ref = f"drive-checkpoint-{name}"
        if ref in self.checkpoints:
            raise ValueError("Immutable checkpoint collision")
        self.checkpoints[ref] = content
        return ref

    def read_checkpoint(self, folder, ref):
        value = self.checkpoints[ref]
        return value + b"tampered" if self.checkpoint_corrupt else value


class FakeStore:
    def __init__(self):
        self.run = None
        self.receipts = []
        self.recorded = []

    def start_full_progress(self, *, execution_id, workspace_key, grant):
        grant.require(workspace_key)
        if self.run is None:
            return None
        if (execution_id, workspace_key, grant.adapter_id) != (
            self.run["execution_id"], self.run["workspace_key"],
            self.run["adapter_id"]):
            return None
        return {**self.run, "receipts": list(self.receipts),
                "state": "COMPLETED" if len(self.receipts) == 12 else "IN_PROGRESS"}

    def open_start_full(self, *, workspace_key, grant, execution_id,
                        protocol, source_fingerprint, progress_folder_id, **kwargs):
        assert kwargs["progress_folder_verified"] and kwargs["policy_approved"]
        assert kwargs["explicit_start_full_approved"]
        grant.require(workspace_key, write=True)
        self.run = dict(run_id="6e8c7347-1972-4444-8625-ec1695f8071d",
                        execution_id=execution_id,workspace_key=workspace_key,
                        adapter_id=grant.adapter_id, protocol=protocol,
                        source_fingerprint=source_fingerprint,
                        progress_folder_id=progress_folder_id)
        return self.run["run_id"]

    def record_stage(self, *, grant, run, run_id, receipt,
                     source_readback_confirmed):
        assert source_readback_confirmed and isinstance(run_id, UUID)
        grant.require(run.workspace_key,write=True)
        assert receipt.stage == len(self.receipts) + 1
        self.receipts.append(dict(stage=receipt.stage,
                                  checkpoint_file_id=receipt.checkpoint_ref,
                                  checkpoint_digest=receipt.checkpoint_digest,
                                  fingerprint=receipt.source_fingerprint,
                                  source_refs=list(receipt.source_refs)))
        self.recorded.append(receipt.stage)
        return len(self.receipts)


def run(store=None, ports=None, grant=None):
    store = store or FakeStore()
    ports = ports or FakePorts()
    result = execute(store=store, ports=ports, grant=grant or authorized(),
                     workspace=WORKSPACE, execution_id=EXECUTION,
                     policy_approved=True, explicit_start_approved=True)
    return result, store, ports


def test_offline_full_run_checks_all_twelve_stage_receipts():
    result, store, ports = run()
    assert result.completed and result.completed_stage == 12
    assert store.recorded == list(range(1, 13))
    assert ports.reads == list(range(1, 13))
    assert len(ports.checkpoints) == 12
    assert all("PROGRESSO_E" in ref for ref in ports.checkpoints)


def test_interrupted_run_resumes_only_after_verified_checkpoint():
    store, ports = FakeStore(), FakePorts()
    ports.fail_stage = 4
    with pytest.raises(IOError, match="unavailable"):
        run(store, ports)
    assert store.recorded == [1, 2, 3]
    ports.fail_stage = None
    result, _, _ = run(store, ports)
    assert result.completed
    assert store.recorded == list(range(1, 13))
    assert ports.reads.count(1) == 1


def test_read_only_identity_cannot_start():
    with pytest.raises(PermissionError):
        run(grant=authorized(write=False))


def test_unapproved_start_is_rejected_before_read():
    ports = FakePorts()
    with pytest.raises(PermissionError):
        execute(store=FakeStore(), ports=ports, grant=authorized(),
                workspace=WORKSPACE, execution_id=EXECUTION,
                policy_approved=False, explicit_start_approved=True)
    assert not ports.reads


def test_manifest_missing_any_stage_fails_closed():
    ports = FakePorts()
    ports.sources = ports.sources[:-1]
    with pytest.raises(ValueError, match="Incomplete"):
        run(ports=ports)


def test_manifest_duplicate_source_fails_closed():
    a = sources()
    with pytest.raises(ValueError, match="Duplicate"):
        fingerprint(a + (a[0],))


@pytest.mark.parametrize("field", ["incomplete_stage", "visual_stage"])
def test_partial_content_or_visual_evidence_blocks_receipt(field):
    store, ports = FakeStore(), FakePorts()
    setattr(ports, field, 3)
    with pytest.raises(ValueError,match="Incomplete source read"):
        run(store, ports)
    assert store.recorded == [1, 2]


def test_checkpoint_readback_failure_blocks_receipt():
    store, ports = FakeStore(), FakePorts()
    ports.checkpoint_corrupt = True
    with pytest.raises(ValueError,match="readback"):
        run(store, ports)
    assert store.recorded == []


def test_manifest_changes_are_rejected_before_next_stage():
    store, ports = FakeStore(), FakePorts()
    original = ports.manifest
    seen = 0
    def changed(grant):
        nonlocal seen
        seen += 1
        s = original(grant)
        return tuple(replace(s[0], digest="b" * 64) if x.stage == 1 else x
                     for x in s) if seen > 1 else s
    ports.manifest = changed
    with pytest.raises(ValueError,match="Source manifest changed"):
        run(store, ports)
    assert not store.recorded


def test_altered_checkpoint_cannot_be_reused_on_resume():
    store, ports = FakeStore(), FakePorts()
    run(store, ports)
    key = next(iter(ports.checkpoints))
    ports.checkpoints[key] += b"unauthorized update"
    with pytest.raises(ValueError,match="Stored checkpoint readback mismatch"):
        run(store, ports)


def test_scope_rejects_sources_outside_grant():
    ports = FakePorts()
    ports.sources = tuple(replace(x, workspace="other.workspace") if x.stage == 7 else x
                          for x in ports.sources)
    with pytest.raises(PermissionError,match="Workspace"):
        run(ports=ports)


def test_fingerprint_is_stable_independent_of_manifest_order():
    assert fingerprint(sources()) == fingerprint(tuple(reversed(sources())))
