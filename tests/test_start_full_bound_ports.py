"""One complete offline E1-E12 integration, with real adapters and fake I/O."""
from datetime import datetime, timezone
from hashlib import sha256

import pytest

from life_mcp.start_full_bound_ports import BoundStartFullPorts
from life_mcp.start_full_drive_progress import DriveProgress
from life_mcp.start_full_executor import Source, execute
from life_mcp.start_full_source_reader import Downloaded
from life_mcp.start_full_inventory import DRIVE_FOLDER_MIME
from life_mcp.workspace_continuity_store import WorkspaceGrant

WORKSPACE="core.registry"
EXE="unique-trusted-execution"
ROOT="canonical-progress-folder"


class Drive:
    def __init__(self):
        self.files={ROOT:{"id":ROOT,"name":"Progresso","mimeType":DRIVE_FOLDER_MIME,
                          "parents":["startfull-root"]}}
        self.content={}

    def get_metadata(self,id):
        return self.files[id]

    def find_child_by_name(self,parent,name):
        return [x for x in self.files.values()
                if parent in x["parents"] and x["name"]==name]

    def create_folder(self,parent,name,props):
        id=f"folder_{len(self.files):010d}"
        self.files[id]=dict(id=id,name=name,mimeType=DRIVE_FOLDER_MIME,
                             parents=[parent],appProperties=dict(props))
        return {"id":id}

    def create_text_file(self,parent,name,data,props):
        id=f"file_{len(self.files):010d}"
        self.files[id]=dict(id=id,name=name,mimeType="text/markdown",
                            parents=[parent],appProperties=dict(props))
        self.content[id]=data
        return {"id":id}

    def download_bytes(self,id):
        return self.content[id]


class Reader:
    def __init__(self,content):
        self.content=content
        self.seen=[]

    def download(self,source):
        self.seen.append(source.ref)
        return Downloaded(source.ref+".md","text/markdown",
                          source.revision,self.content[source.ref])

    def summarize_complete_text(self,source,content):
        return "Verified complete document: " + content

    def inspect_image(self,source,image_name,data):
        return None


class Db:
    def __init__(self):
        self.receipts=[]

    def start_full_progress(self,**kwargs):
        return None

    def open_start_full(self,**kwargs):
        return "6e8c7347-1972-4444-8625-ec1695f8071d"

    def record_stage(self,*,grant,run,run_id,receipt,source_readback_confirmed):
        assert source_readback_confirmed
        assert receipt.stage==len(self.receipts)+1
        self.receipts.append(receipt)
        return len(self.receipts)


def test_bound_components_run_twelve_stages_without_mocking_executor_logic():
    grant=WorkspaceGrant("trusted-user","agent-one",frozenset({WORKSPACE}),True)
    payload={f"drive:document-{i}":f"# Stage {i}\nWhole content".encode()
             for i in range(1,13)}
    manifest=tuple(Source(i,WORKSPACE,f"drive:document-{i}","v1",
                          sha256(payload[f"drive:document-{i}"]).hexdigest())
                   for i in range(1,13))
    drive=Drive()
    progress=DriveProgress(drive,ROOT,WORKSPACE,EXE,grant,
                           datetime(2026,11,24,14,30,tzinfo=timezone.utc))
    reader=Reader(payload)
    ports=BoundStartFullPorts(grant,lambda _:manifest,reader,progress)
    db=Db()
    result=execute(store=db,ports=ports,grant=grant,workspace=WORKSPACE,
                   execution_id=EXE,policy_approved=True,
                   explicit_start_approved=True)
    assert result.completed_stage==12 and result.completed
    assert len(db.receipts)==12
    assert len(reader.seen)==12
    assert len(drive.content)==12
    assert all(drive.download_bytes(r.checkpoint_ref).startswith(b"# E")
               for r in db.receipts)


def test_manifest_adapter_denies_different_authenticated_actor():
    allowed=WorkspaceGrant("trusted-user","agent-one",frozenset({WORKSPACE}),True)
    other=WorkspaceGrant("other-user","agent-one",frozenset({WORKSPACE}),True)
    progress=DriveProgress(Drive(),ROOT,WORKSPACE,EXE,allowed,
                           datetime(2026,11,24,tzinfo=timezone.utc))
    ports=BoundStartFullPorts(allowed,lambda grant:(),Reader({}),progress)
    with pytest.raises(PermissionError,match="identity"):
        ports.manifest(other)
