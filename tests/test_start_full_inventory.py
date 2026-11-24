import pytest

from life_mcp.start_full_inventory import DriveItem, DRIVE_FOLDER_MIME, walk


ROOT = "root-verified"
def folder(id, name):
    return DriveItem(id,name,DRIVE_FOLDER_MIME)
def file(id, name="a.md",version="v1"):
    return DriveItem(id,name,"text/markdown",version, "2026-11-24", 5)


class FakeDrive:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def list_children(self, folder_id, page_token):
        self.calls.append((folder_id,page_token))
        return self.pages[(folder_id,page_token)]


def test_walk_all_pages_and_exclude_archives():
    p=FakeDrive({
        (ROOT,None):((folder("a","Manifesto"), folder("old1","old")), "next"),
        (ROOT,"next"):((folder("ar","99-Historico"),file("index")),None),
        ("a",None):((file("doc"),),None),
    })
    result=walk(port=p,root_id=ROOT)
    assert {f.id for f in result.files} == {"index","doc"}
    assert set(result.skipped_folder_ids) == {"old1","ar"}
    assert result.page_count == 3
    assert not result.is_content_verified
    assert len(result.metadata_fingerprint) == 64
    assert ("old1",None) not in p.calls


def test_stable_fingerprint_independent_of_return_order():
    a=FakeDrive({(ROOT,None):((file("x"),file("y")),None)})
    b=FakeDrive({(ROOT,None):((file("y"),file("x")),None)})
    assert walk(port=a,root_id=ROOT).metadata_fingerprint == walk(
        port=b,root_id=ROOT).metadata_fingerprint


def test_changed_revision_changes_fingerprint():
    a=FakeDrive({(ROOT,None):((file("x",version="v1"),),None)})
    b=FakeDrive({(ROOT,None):((file("x",version="v2"),),None)})
    assert walk(port=a,root_id=ROOT).metadata_fingerprint != walk(
        port=b,root_id=ROOT).metadata_fingerprint


@pytest.mark.parametrize("pages,reason",[
    ({(ROOT,None):((file("x"),file("x")),None)},"Duplicate"),
    ({(ROOT,None):((file("x"),),"same"),(ROOT,"same"):((),"same")},"pagination loop"),
    ({(ROOT,None):((folder("a","A"),),None),("a",None):((folder(ROOT,"Back"),),None)},"Duplicate"),
    ({(ROOT,None):((DriveItem("invalid","oops",""),),None)},"Missing"),
])
def test_fail_closed_on_bad_provider_data(pages,reason):
    with pytest.raises(ValueError,match=reason):
        walk(port=FakeDrive(pages),root_id=ROOT)


def test_bounded_inventory_does_not_claim_completeness():
    p=FakeDrive({(ROOT,None):((file("x"),file("y")),None)})
    with pytest.raises(ValueError,match="File limit"):
        walk(port=p,root_id=ROOT,max_files=1)
