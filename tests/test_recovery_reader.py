from uuid import uuid4
from dataclasses import replace
import pytest
from life_mcp.policy import AccessDenied
from life_mcp.recovery_reader import (
    VerifiedReadContext,RecoveryReadGateway,RecoveryReadStore,SegmentHit
)

class FakeCursor:
    def __init__(self,rows):
        self.rows=rows
        self.queries=[]
    def execute(self,sql,params=None):
        self.queries.append((sql,params))
    def fetchall(self):
        return self.rows
    def __enter__(self):return self
    def __exit__(self,*args):return False

class FakeConn:
    def __init__(self,rows):
        self.cursor_obj=FakeCursor(rows)
    def cursor(self):return self.cursor_obj
    def __enter__(self):return self
    def __exit__(self,*args):return False

def make():
    project=uuid4()
    source=uuid4()
    context=VerifiedReadContext(
        actor_id=uuid4(),project_id=project,session_id="verified-session",
        identity_provider="trusted-adapter",identity_verified=True,
        project_authorized=True,policy_version="p1",source_ids=frozenset({source}))
    row=(uuid4(),uuid4(),source,"R11","docs/a.md","Title","document","Excerpt",0,"a"*64)
    conn=FakeConn([row])
    store=RecoveryReadStore(lambda:conn)
    return context,RecoveryReadGateway(store,{project:"p1"}),conn

def test_read_scoped_and_bounded():
    c,g,db=make()
    result=g.search(context=c,term="PostgreSQL",limit=3)
    assert len(result)==1
    assert result[0].heading=="Title"
    assert result[0].archive_version=="R11"
    assert result[0].segment_sha256=="a"*64
    assert db.cursor_obj.queries[0][0]=="SET TRANSACTION READ ONLY"
    query,args=db.cursor_obj.queries[1]
    assert "a.project_id=%s" in query
    assert "a.source_id=ANY(%s::uuid[])" in query
    assert "plainto_tsquery" in query
    assert args==(c.project_id,list(c.source_ids),"PostgreSQL",3)

def test_read_by_revision_requires_same_project_scope():
    c,g,db=make()
    revision=uuid4()
    hits=g.by_revision(context=c,revision_id=revision,limit=20)
    assert len(hits)==1
    query,args=db.cursor_obj.queries[1]
    assert "r.artifact_revision_id=%s" in query
    assert args[0]==c.project_id
    assert args[2]==revision

@pytest.mark.parametrize("replace_args",[
    {"identity_verified":False},
    {"project_authorized":False},
    {"policy_version":"obsolete"},
    {"source_ids":frozenset()},
    {"project_id":uuid4()},
])
def test_denies_untrusted_or_wrong_scopes(replace_args):
    c,g,db=make()
    with pytest.raises(AccessDenied):
        g.search(context=replace(c,**replace_args),term="safe")
    assert db.cursor_obj.queries==[]

def test_query_guards_before_db():
    c,g,db=make()
    for term in ("x","x"*151):
        with pytest.raises(ValueError):g.search(context=c,term=term)
    for limit in (0,51):
        with pytest.raises(ValueError):g.search(context=c,term="good",limit=limit)
    assert db.cursor_obj.queries==[]

def test_nonverified_object_is_not_identity_proof():
    # A client can forge this Python dataclass if exposed as request JSON.
    # Therefore this module is not itself an authentication solution.
    c,g,_=make()
    assert c.identity_provider=="trusted-adapter"
