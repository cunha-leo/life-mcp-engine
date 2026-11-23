from types import SimpleNamespace

import pytest

from life_mcp.oauth_context_tools import (
    trusted_identity, APP_CLIENT, APP_AUDIENCE,
    provisioned_workspaces, workspace_context
)


def token(*, subject="authelia-subject-verified", client=APP_CLIENT,
          resource=APP_AUDIENCE, scopes=("openid","profile")):
    return SimpleNamespace(subject=subject,client_id=client,
                           resource=resource,scopes=scopes)


@pytest.mark.parametrize("untrusted", [
    None,
    token(subject=""),
    token(client="foreign-app"),
    token(resource="https://other.invalid/mcp"),
    token(scopes=("profile",)),
])
def test_identity_fail_closed(untrusted):
    with pytest.raises(PermissionError):
        trusted_identity(untrusted)


def test_verified_token_identity():
    assert trusted_identity(token())==("authelia-subject-verified",APP_CLIENT)


def test_private_tool_requires_auth_before_database(monkeypatch):
    import life_mcp.oauth_context_tools as ctx
    monkeypatch.setattr(ctx,"connect_db",lambda:pytest.fail("Unauthenticated DB read"))
    with pytest.raises(PermissionError):
        ctx.workspace_context(None,workspace_key="core.registry")
    with pytest.raises(PermissionError):
        ctx.provisioned_workspaces(None)


class Cursor:
    def __init__(self,rows):
        self.rows=list(rows);self.executed=[]
    def execute(self,sql,args):
        self.executed.append((sql,args))
        self.current=self.rows.pop(0)
    def fetchone(self):
        return self.current[0] if self.current else None
    def fetchall(self):
        return self.current
    def __enter__(self):return self
    def __exit__(self,*_):return False


class Connection:
    def __init__(self,c):self.c=c
    def cursor(self):return self.c
    def __enter__(self):return self
    def __exit__(self,*_):return False


def test_authorized_context_calls_scoped_sql_only(monkeypatch):
    import life_mcp.oauth_context_tools as ctx
    c=Cursor([
        [("core.registry",)],
        [(1,"M3.9 indexed","Continue onboarding","a"*64,"DB_ONLY")],
        [],
    ])
    monkeypatch.setattr(ctx,"connect_db",lambda:Connection(c))
    x=workspace_context(token(),workspace_key="core.registry")
    assert x["handoff"]["evidence_status"]=="DB_ONLY"
    assert x["document_matches"]==[]
    assert all("oauth_" in sql for sql,_ in c.executed)
    assert all(args[:2]==("authelia-subject-verified",APP_CLIENT)
               for _,args in c.executed)


def test_other_workspace_denied_before_any_content_query(monkeypatch):
    import life_mcp.oauth_context_tools as ctx
    c=Cursor([[]])
    monkeypatch.setattr(ctx,"connect_db",lambda:Connection(c))
    with pytest.raises(PermissionError):
        workspace_context(token(),workspace_key="ventures.upexflow")
    assert len(c.executed)==1


def test_login_enqueues_approval_without_content(monkeypatch):
    import life_mcp.oauth_context_tools as ctx
    c=Cursor([[(False,)],[]])
    monkeypatch.setattr(ctx,"connect_db",lambda:Connection(c))
    response=provisioned_workspaces(token())
    assert response["status"]=="PENDING_OWNER_APPROVAL"
    assert response["authorized_workspaces"]==[]
    assert "authelia-subject-verified" not in str(response)
