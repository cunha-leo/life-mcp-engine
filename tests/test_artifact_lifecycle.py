from hashlib import sha256
from pathlib import Path
import pytest

from life_mcp.artifact_catalog import ArtifactRecord,SqliteArtifactCatalog,retrieve_artifact
from life_mcp.artifact_service import UploadRequest,store_artifact,course_structure
from life_mcp.workspace_routing import route_workspace, RouteDecision
from life_mcp.launchpad_policy import launchpad_action,LaunchpadContext,BootstrapAction
from life_mcp.contracts import ProjectStatus


class FakeDrive:
    def __init__(self):
        self.files={}
        self.upload_calls=0
        self.fail_readback=False

    def upload(self, *, parent_drive_id, filename, contents, mime_type, idempotency_key):
        self.upload_calls+=1
        file_id="drive-artifact-"+idempotency_key
        self.files[file_id]=(parent_drive_id,filename,contents,mime_type)
        return file_id, "rev1"

    def read_file(self, file_id):
        data=self.files[file_id][2]
        return b"tampered" if self.fail_readback else data

    def list_folder(self, folder_id):
        return [{"id":fid,"name":v[1],"mimeType":v[3]}
                for fid,v in self.files.items() if v[0]==folder_id]


def params(tmp_path):
    cat=SqliteArtifactCatalog(str(tmp_path/"life-local.sqlite3"))
    drive=FakeDrive()
    authorized=frozenset({"course-mca"})
    folders=frozenset({"drive-course-aula-05"})
    payload=b"PNG original educational diagram"
    request=UploadRequest(
        artifact_id="infographic-05",workspace_id="course-mca",
        folder_id="drive-course-aula-05",filename="Aula-05-Infografico.png",
        mime_type="image/png",contents=payload,kind="infographic",
        title="Infografico fluxo de automacao",session_id="chat-1",
        adapter_id="chatgpt",lesson="05",module="M1",
        subject="fluxo de automacao",tags=("n8n","revisao"))
    return cat,drive,authorized,folders,request


def test_creates_and_recovers_infographic_in_next_session(tmp_path):
    cat,drive,scope,folders,r=params(tmp_path)
    item=store_artifact(request=r,catalog=cat,drive=drive,
                        authorized_workspaces=scope,authorized_folders=folders)
    assert item.sha256==sha256(r.contents).hexdigest()
    # Simulate a separate process/agent opening same persistent catalog.
    reopened=SqliteArtifactCatalog(cat.database)
    found=retrieve_artifact(catalog=reopened,source=drive,authorized_workspaces=scope,
                            workspace_id="course-mca",query="automacao",kind="infographic",lesson="05")
    assert len(found)==1 and found[0][1]==r.contents
    assert found[0][0].adapter_id=="chatgpt"
    assert course_structure(drive=drive,folder_id=r.folder_id,authorized_folders=folders)[0]["name"]==r.filename


def test_no_write_outside_existing_folder(tmp_path):
    cat,drive,scope,folders,r=params(tmp_path)
    with pytest.raises(PermissionError):
        store_artifact(request=r,catalog=cat,drive=drive,
                       authorized_workspaces=scope,authorized_folders=frozenset())
    assert drive.upload_calls==0


def test_failed_readback_never_indexed(tmp_path):
    cat,drive,scope,folders,r=params(tmp_path)
    drive.fail_readback=True
    with pytest.raises(ValueError,match="readback"):
        store_artifact(request=r,catalog=cat,drive=drive,
                       authorized_workspaces=scope,authorized_folders=folders)
    assert cat.search(authorized_workspaces=scope,workspace_id="course-mca")==[]


def test_changed_asset_detected(tmp_path):
    cat,drive,scope,folders,r=params(tmp_path)
    item=store_artifact(request=r,catalog=cat,drive=drive,
                        authorized_workspaces=scope,authorized_folders=folders)
    drive.files[item.drive_file_id]=(r.folder_id,r.filename,b"corrupt",r.mime_type)
    with pytest.raises(ValueError,match="mismatch"):
        retrieve_artifact(catalog=cat,source=drive,authorized_workspaces=scope,
                          workspace_id="course-mca",query="automacao")


def test_idempotent_and_revision_collision(tmp_path):
    cat,drive,scope,folders,r=params(tmp_path)
    item=store_artifact(request=r,catalog=cat,drive=drive,
                        authorized_workspaces=scope,authorized_folders=folders)
    cat.register(item,authorized_workspaces=scope)
    changed=ArtifactRecord(item.artifact_id,item.workspace_id,item.drive_file_id,
                           item.parent_drive_id,item.kind,item.title,"a"*64,
                           "rev2",item.session_id,item.adapter_id)
    with pytest.raises(ValueError,match="revision changed"):
        cat.register(changed,authorized_workspaces=scope)


def test_existing_automation_course_route():
    r=route_workspace(workspace_key="automatiklabs",authorized_roots=frozenset({"automation"}))
    assert r.decision is RouteDecision.EXISTING
    assert r.folder_id=="1MoBu2f5jpVbbh2ZDtFXBHRQrkY3e4Fa1"


def test_new_saas_course_proposed_under_existing_systems():
    r=route_workspace(domain="systems",new_name="Curso SaaS XYZ",
                      authorized_roots=frozenset({"systems"}))
    assert r.decision is RouteDecision.PROPOSE_CHILD
    assert r.parent_id=="1BJ6CPsMdLJqGcpEtjqEBbV0rTlPxgRPX"
    assert r.requires_confirmation


def test_unknown_course_requires_choice():
    assert route_workspace(authorized_roots=frozenset({"courses","systems"})).decision is RouteDecision.NEEDS_CHOICE


def test_new_project_policy_auto_start_full():
    c=LaunchpadContext(ProjectStatus.NEW,True,True,True,False)
    assert launchpad_action(c) is BootstrapAction.INITIALIZE
    assert launchpad_action(LaunchpadContext(ProjectStatus.NEW,True,False,True,False)) is BootstrapAction.RESOLVE
    assert launchpad_action(LaunchpadContext(ProjectStatus.NEW,True,True,False,False)) is BootstrapAction.REQUIRE_POLICY


def test_existing_without_checkpoint_reconcile():
    c=LaunchpadContext(ProjectStatus.IN_PROGRESS,True,False,True,False)
    assert launchpad_action(c) is BootstrapAction.RECONCILE


def test_blocked_never_bootstraps():
    c=LaunchpadContext(ProjectStatus.BLOCKED,True,True,True,True)
    assert launchpad_action(c) is BootstrapAction.BLOCK
