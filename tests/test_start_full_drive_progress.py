from datetime import datetime, timezone
import pytest

from life_mcp.start_full_drive_progress import DriveProgress
from life_mcp.start_full_inventory import DRIVE_FOLDER_MIME
from life_mcp.workspace_continuity_store import WorkspaceGrant


ROOT="progress-root-verified"
WORKSPACE="core.registry"
EXEC="trusted-execution"


class MemoryDrive:
    def __init__(self):
        self.items={ROOT:{"id":ROOT,"mimeType":DRIVE_FOLDER_MIME,
                          "name":"Progresso","parents":["startfull-root"]}}
        self.blobs={}

    def get_metadata(self,file_id):
        return self.items[file_id]

    def find_child_by_name(self,parent_id,name):
        return [x for x in self.items.values()
                if parent_id in x.get("parents",()) and x.get("name")==name]

    def create_folder(self,parent_id,name,properties):
        ident=f"folder_{len(self.items):012d}"
        self.items[ident]={"id":ident,"name":name,"mimeType":DRIVE_FOLDER_MIME,
                           "parents":[parent_id],"appProperties":dict(properties)}
        return {"id":ident}

    def create_text_file(self,parent_id,name,content,properties):
        ident=f"file_{len(self.items):012d}"
        self.items[ident]={"id":ident,"name":name,"mimeType":"text/markdown",
                           "parents":[parent_id],"appProperties":dict(properties)}
        self.blobs[ident]=content
        return {"id":ident}

    def download_bytes(self,file_id):
        return self.blobs[file_id]


def grant(write=True):
    return WorkspaceGrant("verified-actor","agent-one",frozenset({WORKSPACE}),write)


def progress(api=None,existing=None,write=True):
    return DriveProgress(api or MemoryDrive(),ROOT,WORKSPACE,EXEC,grant(write),
                         datetime(2026,11,24,14,20,tzinfo=timezone.utc),
                         existing_folder_id=existing)


def test_exclusive_folder_checkpoint_and_readback():
    api=MemoryDrive()
    p=progress(api)
    folder=p.create_or_verify_folder(EXEC,grant())
    assert folder.startswith("folder_")
    assert api.get_metadata(folder)["name"]=="agent-one_2026-11-24_1420"
    assert p.create_or_verify_folder(EXEC,grant())==folder
    ref=p.create_checkpoint(folder,"PROGRESSO_E1_1.md",b"verified bytes")
    assert p.read_checkpoint(folder,ref)==b"verified bytes"
    assert p.create_checkpoint(folder,"PROGRESSO_E1_1.md",b"verified bytes")==ref
    with pytest.raises(ValueError,match="content conflict"):
        p.create_checkpoint(folder,"PROGRESSO_E1_1.md",b"different bytes")


def test_existing_folder_requires_exact_owner_and_parent():
    api=MemoryDrive()
    p=progress(api)
    folder=p.create_or_verify_folder(EXEC,grant())
    resumed=progress(api,existing=folder)
    assert resumed.create_or_verify_folder(EXEC,grant())==folder
    api.items[folder]["appProperties"]["life_adapter_id"]="someone-else"
    with pytest.raises(PermissionError,match="binding"):
        progress(api,existing=folder).create_or_verify_folder(EXEC,grant())


def test_wrong_execution_and_readonly_grant_are_rejected():
    api=MemoryDrive()
    p=progress(api)
    with pytest.raises(PermissionError):
        p.create_or_verify_folder("other-execution",grant())
    with pytest.raises(PermissionError):
        progress(api,write=False).create_or_verify_folder(EXEC,grant(write=False))


def test_different_progress_folder_is_never_written_to():
    p=progress()
    folder=p.create_or_verify_folder(EXEC,grant())
    with pytest.raises(PermissionError):
        p.create_checkpoint("someone-elses-folder","PROGRESSO_E1_1.md",b"xx")
    with pytest.raises(PermissionError):
        p.read_checkpoint("someone-elses-folder","file_000000000012")


def test_reuse_by_folder_name_is_not_accepted():
    api=MemoryDrive()
    progress(api).create_or_verify_folder(EXEC,grant())
    with pytest.raises(ValueError,match="collision"):
        progress(api).create_or_verify_folder(EXEC,grant())


def test_modified_drive_binding_blocks_readback():
    api=MemoryDrive()
    p=progress(api)
    folder=p.create_or_verify_folder(EXEC,grant())
    ref=p.create_checkpoint(folder,"PROGRESSO_E4_1.md",b"verified")
    api.items[ref]["parents"]=["another-run"]
    with pytest.raises(PermissionError,match="outside"):
        p.read_checkpoint(folder,ref)


@pytest.mark.parametrize("name",["../PROGRESSO_E1_1.md","PROGRESSO_E13_1.md","PROGRESSO_E1_0.md","checkpoint.md"])
def test_invalid_checkpoint_name_is_rejected(name):
    p=progress()
    folder=p.create_or_verify_folder(EXEC,grant())
    with pytest.raises(ValueError):
        p.create_checkpoint(folder,name,b"hello")


def test_orphan_readback_recovery_refuses_foreign_binding():
    api=MemoryDrive()
    p=progress(api)
    folder=p.create_or_verify_folder(EXEC,grant())
    ref=p.create_checkpoint(folder,"PROGRESSO_E2_1.md",b"verified")
    api.items[ref]["appProperties"]["life_execution_id"]="other"
    with pytest.raises(PermissionError,match="binding"):
        p.create_checkpoint(folder,"PROGRESSO_E2_1.md",b"verified")


def test_duplicate_orphan_names_are_rejected():
    api=MemoryDrive()
    p=progress(api)
    folder=p.create_or_verify_folder(EXEC,grant())
    p.create_checkpoint(folder,"PROGRESSO_E2_1.md",b"verified")
    api.create_text_file(folder,"PROGRESSO_E2_1.md",b"verified",p._properties())
    with pytest.raises(ValueError,match="Ambiguous"):
        p.create_checkpoint(folder,"PROGRESSO_E2_1.md",b"verified")
