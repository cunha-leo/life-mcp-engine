from hashlib import sha256
import pytest

from life_mcp.start_full_manifest_builder import StageRoot, build_manifest
from life_mcp.start_full_inventory import DriveItem
from life_mcp.workspace_continuity_store import WorkspaceGrant


WORKSPACE="core.registry"
ROOTS=tuple(StageRoot(i,f"folder-stage-{i:02}",WORKSPACE)
            for i in range(1,13))


class Inventory:
    def __init__(self):
        self.visited=[]
        self.unsupported=False

    def list_children(self,folder,page_token):
        self.visited.append(folder)
        index=int(folder.rsplit("-",1)[-1])
        name=f"source-{index}.zip" if self.unsupported else f"source-{index}.md"
        return ((DriveItem(f"source-id-{index:02}",name,"text/markdown","v1","now",24),),None)


class Files:
    def __init__(self):
        self.revision="v1"
        self.changed=None
        self.calls=[]

    def current_revision(self,id):
        return "v2" if self.changed==id else self.revision

    def download_by_id(self,id):
        self.calls.append(id)
        return f"# {id}\nall content".encode()


def grant(workspace=WORKSPACE):
    return WorkspaceGrant("trusted-actor","trusted-adapter",frozenset({workspace}))


def build(roots=ROOTS,authorized_roots=frozenset(ROOTS),inventory=None,files=None):
    inv=inventory or Inventory()
    f=files or Files()
    return build_manifest(roots=roots,authorized_roots=authorized_roots,
                          grant=grant(),inventory=inv,files=f)


def test_full_inventory_builds_twelve_content_hashes():
    sources=build()
    assert len(sources)==12
    assert {s.stage for s in sources}==set(range(1,13))
    assert all(s.digest==sha256(f"# {s.ref[6:]}\nall content".encode()).hexdigest()
               for s in sources)


def test_unapproved_folder_denied_before_any_drive_read():
    inv=Inventory()
    with pytest.raises(PermissionError,match="Unapproved"):
        build(authorized_roots=frozenset(ROOTS[:-1]),inventory=inv)
    assert not inv.visited


def test_changed_revision_blocks_snapshot():
    files=Files()
    files.changed="source-id-01"
    with pytest.raises(ValueError,match="Source changed"):
        build(files=files)


def test_unclassified_binary_is_never_silently_skipped():
    inv=Inventory()
    inv.unsupported=True
    with pytest.raises(ValueError,match="Unsupported"):
        build(inventory=inv)


def test_missing_stage_is_not_marked_complete():
    with pytest.raises(ValueError,match="Incomplete E1-E12"):
        build(roots=ROOTS[:-1])


def test_duplicate_stage_root_rejected():
    with pytest.raises(ValueError,match="duplicate"):
        build(roots=ROOTS+(ROOTS[0],))
