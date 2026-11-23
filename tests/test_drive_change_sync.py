import pytest

from life_mcp.drive_change_sync import SqliteDriveMirror,DriveRoot,FOLDER
from life_mcp.google_drive_changes import GoogleDriveV3MetadataPort


def file(id,name,parent,kind="application/pdf",version="1",trashed=False):
    return {"id":id,"name":name,"parents":[parent],"mimeType":kind,
            "version":version,"modifiedTime":"2026-11-23T15:00:00Z",
            "trashed":trashed}


class FakeDrive:
    def __init__(self):
        self.initial={
            "life":[file("courses","Courses","life",FOLDER)],
            "courses":[file("unb","UNB","courses",FOLDER),file("archive","Old","courses",FOLDER)],
            "unb":[file("lesson","aula-01.pdf","unb")],
            "archive":[],
        }
        self.responses={}
    def start_token(self):
        return "t0"
    def list_children(self,folder_id):
        return self.initial.get(folder_id,[])
    def list_changes(self,token):
        return self.responses[token]


def initial(tmp_path):
    d=FakeDrive()
    s=SqliteDriveMirror(str(tmp_path/"mirror.sqlite"),(DriveRoot("knowledge","life"),))
    assert s.initialize(d)=={"folders_scanned":4,"items_found":4,"cursor_saved":True}
    return d,s


def status(snapshot,file_id):
    return next(i for i in snapshot if i["file_id"]==file_id)


def test_baseline_discovers_nested_files(tmp_path):
    d,s=initial(tmp_path)
    assert status(s.snapshot(),"lesson")["workspace_key"]=="knowledge"
    assert status(s.snapshot(),"lesson")["availability"]=="ACTIVE"
    assert s.cursor()=="t0"


def test_manual_addition_discovered_without_manifest(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"new","file":file("new","flashcards.pdf","unb")}],
                       "newStartPageToken":"t1"}
    result=s.poll(d)
    assert result["events_processed"]==1
    assert status(s.snapshot(),"new")["availability"]=="ACTIVE"
    assert s.cursor()=="t1"


def test_move_course_to_old_preserves_children_and_file_ids(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"unb","file":file("unb","UNB","archive",FOLDER,version="2")}],
                       "newStartPageToken":"t1"}
    s.poll(d)
    snap=s.snapshot()
    assert status(snap,"lesson")["availability"]=="ACTIVE"
    assert status(snap,"unb")["parent_id"]=="archive"
    assert status(snap,"lesson")["file_id"]=="lesson"
    assert status(snap,"lesson")["lifecycle_hint"]=="ARCHIVE_PATH"
    assert s.cursor()=="t1"


def test_edit_file_preserves_identity_and_updates_revision(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"lesson","file":file("lesson","aula-01-revista.pdf","unb",version="3")}],
                       "newStartPageToken":"t1"}
    s.poll(d)
    updated=status(s.snapshot(),"lesson")
    assert updated["name"]=="aula-01-revista.pdf"
    assert updated["version"]=="3"
    assert updated["file_id"]=="lesson"


def test_removed_marks_unavailable_without_deleting_history(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"lesson","removed":True}],
                       "newStartPageToken":"t1"}
    s.poll(d)
    assert status(s.snapshot(),"lesson")["availability"]=="UNAVAILABLE"
    assert ("lesson","REMOVED_OR_ACCESS_LOST") in s.events()


def test_removed_folder_makes_descendants_unavailable(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"unb","removed":True}],
                       "newStartPageToken":"t1"}
    s.poll(d)
    assert status(s.snapshot(),"lesson")["availability"]=="UNAVAILABLE"


def test_move_to_unknown_parent_is_pending_not_deleted(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"unb","file":file("unb","UNB","unknown",FOLDER)}],
                       "newStartPageToken":"t1"}
    s.poll(d)
    assert status(s.snapshot(),"unb")["availability"]=="PENDING_RECONCILIATION"
    assert status(s.snapshot(),"lesson")["availability"]=="PENDING_RECONCILIATION"


def test_rollback_page_on_invalid_identity(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"new","file":file("new","valid.pdf","unb")},
                                    {"fileId":"other","file":file("mismatch","bad.pdf","unb")}],
                       "newStartPageToken":"t1"}
    with pytest.raises(ValueError,match="Mismatched"):
        s.poll(d)
    assert s.cursor()=="t0"
    assert "new" not in [x["file_id"] for x in s.snapshot()]


def test_paginated_changes_commit_each_page(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"new1","file":file("new1","lesson2.txt","unb")}],
                       "nextPageToken":"t1"}
    d.responses["t1"]={"changes":[{"fileId":"new2","file":file("new2","lesson3.txt","unb")}],
                       "newStartPageToken":"t2"}
    assert s.poll(d)["events_processed"]==2
    assert s.cursor()=="t2"
    assert all(status(s.snapshot(),i)["availability"]=="ACTIVE" for i in ("new1","new2"))


def test_no_change_cursor_advances(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[],"newStartPageToken":"t1"}
    assert s.poll(d)["events_processed"]==0
    assert s.cursor()=="t1"


def test_missing_next_token_never_advances_cursor(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"new","file":file("new","new.pdf","unb")}]}
    with pytest.raises(ValueError,match="No next"):
        s.poll(d)
    assert s.cursor()=="t0"


class Call:
    def __init__(self,answer):
        self.answer=answer
    def execute(self):
        return self.answer


class FakeService:
    def __init__(self):
        self.list_args=[]
    def getStartPageToken(self,**kw):
        assert kw["supportsAllDrives"]
        return Call({"startPageToken":"abc"})
    def list(self,**kw):
        self.list_args.append(kw)
        if "q" in kw:
            return Call({"files":[file("child","abc","parent")]})
        return Call({"changes":[],"newStartPageToken":"def"})


class FakeApi:
    def __init__(self):
        self.endpoint=FakeService()
    def changes(self):
        return self.endpoint
    def files(self):
        return self.endpoint


def test_drive_v3_port_uses_official_change_cursor_api():
    c=FakeApi()
    port=GoogleDriveV3MetadataPort(c)
    assert port.start_token()=="abc"
    assert port.list_children("parent")[0]["id"]=="child"
    assert port.list_changes("abc")["newStartPageToken"]=="def"
    assert c.endpoint.list_args[-1]["includeRemoved"] is True


def test_new_folder_with_files_is_discovered_recursively(tmp_path):
    d,s=initial(tmp_path)
    d.initial["newcourse"]=[file("notes","module-1.md","newcourse"),
                             file("subfolder","Module-2","newcourse",FOLDER)]
    d.initial["subfolder"]=[file("flashcard","flashcards.pdf","subfolder")]
    d.responses["t0"]={"changes":[{"fileId":"newcourse","file":file("newcourse","SaaS","courses",FOLDER)}],
                       "newStartPageToken":"t1"}
    result=s.poll(d)
    assert result["events_processed"]==4
    assert status(s.snapshot(),"flashcard")["workspace_key"]=="knowledge"
    assert s.cursor()=="t1"


def test_failure_during_new_folder_walk_does_not_advance(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[{"fileId":"newcourse","file":file("newcourse","SaaS","courses",FOLDER)}],
                       "newStartPageToken":"t1"}
    def failed(folder):
        raise ConnectionError("Drive unavailable")
    d.list_children=failed
    with pytest.raises(ConnectionError):
        s.poll(d)
    assert s.cursor()=="t0"
    assert "newcourse" not in [r["file_id"] for r in s.snapshot()]

def test_unrelated_drive_changes_are_not_collected(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[
        {"fileId":"private-file","file":file("private-file","private.pdf","different-root")},
        {"fileId":"private-folder","file":file("private-folder","Secrets","different-root",FOLDER)},
        {"fileId":"unrelated-removed","removed":True},
        {"fileId":"actual","file":file("actual","aula2.pdf","unb")}],
        "newStartPageToken":"t1"}
    s.poll(d)
    assert "actual" in [x["file_id"] for x in s.snapshot()]
    for hidden in ("private-file","private-folder","unrelated-removed"):
        assert hidden not in [x["file_id"] for x in s.snapshot()]
    assert s.cursor()=="t1"


def test_new_nested_child_before_parent_is_accepted(tmp_path):
    d,s=initial(tmp_path)
    d.responses["t0"]={"changes":[
        {"fileId":"child","file":file("child","notes.txt","new-folder")},
        {"fileId":"new-folder","file":file("new-folder","NewCourse","courses",FOLDER)}],
        "newStartPageToken":"t1"}
    s.poll(d)
    assert status(s.snapshot(),"child")["workspace_key"]=="knowledge"
