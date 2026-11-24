"""Internal Start-Full orchestration. Only a trusted host may supply ports.
No conversational writer or implicit global grant is exposed."""
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Protocol
from uuid import UUID

from .start_full_progress import StartFullRun, VerifiedStage, checkpoint_digest
from .start_full_scope import STAGES
from .workspace_continuity_store import WorkspaceGrant, PostgresWorkspaceContinuity


@dataclass(frozen=True)
class Source:
    stage: int
    workspace: str
    ref: str
    revision: str
    digest: str


@dataclass(frozen=True)
class ReadEvidence:
    ref: str
    revision: str
    digest: str
    complete: bool
    visual_complete: bool
    summary: str


class TrustedPorts(Protocol):
    def manifest(self, grant: WorkspaceGrant) -> tuple[Source, ...]: ...
    def create_or_verify_folder(self, execution_id: str, grant: WorkspaceGrant) -> str: ...
    def read(self, source: Source) -> ReadEvidence: ...
    def create_checkpoint(self, folder: str, name: str, content: bytes) -> str: ...
    def read_checkpoint(self, folder: str, ref: str) -> bytes: ...


def fingerprint(sources: tuple[Source, ...]) -> str:
    if not sources or {s.stage for s in sources} != set(range(1, 13)):
        raise ValueError("Incomplete E1-E12 manifest")
    keys = [(s.stage, s.ref) for s in sources]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate manifest source")
    if any(not (s.workspace and s.ref and s.revision and len(s.digest) == 64
                and all(c in '0123456789abcdef' for c in s.digest)) for s in sources):
        raise ValueError("Incomplete source identity")
    payload = json.dumps([vars(s) for s in sorted(sources, key=lambda s: (s.stage,s.ref))],
                         sort_keys=True, separators=(',', ':')).encode()
    return sha256(payload).hexdigest()


def execute(*, store: PostgresWorkspaceContinuity, ports: TrustedPorts,
            grant: WorkspaceGrant, workspace: str, execution_id: str,
            policy_approved: bool, explicit_start_approved: bool) -> StartFullRun:
    """Advance only after complete reads and checkpoint readback.
    Host must authenticate identity and serialize calls for each execution.
    Ports must be independently verified, scoped and immutable on retry.
    """
    grant.require(workspace, write=True)
    if not execution_id or not policy_approved or not explicit_start_approved:
        raise PermissionError("Trusted execution and explicit policy approval required")
    sources = ports.manifest(grant)
    for source in sources:
        grant.require(source.workspace)
    digest = fingerprint(sources)
    existing = store.start_full_progress(execution_id=execution_id,
                                         workspace_key=workspace, grant=grant)
    if existing and (existing['source_fingerprint'] != digest
                     or existing['protocol'] != 'v1.6'
                     or existing['state'] not in ('IN_PROGRESS','INTERRUPTED','COMPLETED')):
        raise ValueError("Existing execution requires reconciliation")
    folder = ports.create_or_verify_folder(execution_id, grant)
    if existing and existing['progress_folder_id'] != folder:
        raise PermissionError("Progress folder mismatch")
    run = StartFullRun(execution_id, grant.adapter_id, workspace, 'v1.6', digest)
    run_id = UUID(existing['run_id'] if existing else store.open_start_full(
        workspace_key=workspace, grant=grant, execution_id=execution_id,
        protocol='v1.6', source_fingerprint=digest, progress_folder_id=folder,
        progress_folder_verified=True, policy_approved=policy_approved,
        explicit_start_full_approved=explicit_start_approved))
    for row in existing['receipts'] if existing else ():
        refs = tuple(row['source_refs'])
        data = ports.read_checkpoint(folder, row['checkpoint_file_id'])
        if checkpoint_digest(execution_id=execution_id, stage=row['stage'],
                             source_refs=refs, content=data) != row['checkpoint_digest']:
            raise ValueError("Stored checkpoint readback mismatch")
        run = run.record(VerifiedStage(row['stage'],execution_id,grant.adapter_id,
            workspace,row['fingerprint'],refs,row['checkpoint_file_id'],row['checkpoint_digest']))
    for step in STAGES[len(run.stages):]:
        if fingerprint(ports.manifest(grant)) != digest:
            raise ValueError("Source manifest changed")
        evidence = []
        for source in sorted((s for s in sources if s.stage == step.number), key=lambda s:s.ref):
            item = ports.read(source)
            if ((item.ref,item.revision,item.digest) != (source.ref,source.revision,source.digest)
                or not item.complete or not item.visual_complete or not item.summary.strip()):
                raise ValueError("Incomplete source read: " + source.ref)
            evidence.append(item)
        refs = tuple(e.ref + '@' + e.revision + '#' + e.digest for e in evidence)
        content = (f"# E{step.number} {step.label}\n\n"
                   + "\n\n".join(e.ref + "\n\n" + e.summary for e in evidence)).encode()
        if fingerprint(ports.manifest(grant)) != digest:
            raise ValueError("Source manifest changed during read")
        ref = ports.create_checkpoint(folder, f'PROGRESSO_E{step.number}_1.md', content)
        if ports.read_checkpoint(folder, ref) != content:
            raise ValueError("Checkpoint readback mismatch")
        receipt = VerifiedStage(step.number,execution_id,grant.adapter_id,workspace,digest,
            refs,ref,checkpoint_digest(execution_id=execution_id,stage=step.number,
                                       source_refs=refs,content=content))
        store.record_stage(grant=grant,run=run,run_id=run_id,receipt=receipt,
                           source_readback_confirmed=True)
        run = run.record(receipt)
    return run
