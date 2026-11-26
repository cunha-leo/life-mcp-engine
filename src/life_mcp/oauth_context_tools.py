"""Authenticated workspace-memory reader for the LIFE MCP resource server.

The request's subject comes from an Authelia JWT verified by FastMCP,
never from model-supplied arguments. PostgreSQL functions independently
enforce per-subject/client workspace grants. No unrestricted table SELECT.
"""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path

APP_CLIENT = "chatgpt-life"
APP_AUDIENCE = "https://lifemcp.upexflow.com/mcp"


def trusted_identity(token) -> tuple[str, str]:
    if token is None:
        raise PermissionError("Verified OAuth access token required")
    client = getattr(token, "client_id", None)
    subject = getattr(token, "subject", None)
    scopes = getattr(token, "scopes", ())
    resource = getattr(token, "resource", None)
    if (client != APP_CLIENT or not isinstance(subject, str)
            or len(subject) < 8 or "openid" not in scopes
            or str(resource).rstrip("/") != APP_AUDIENCE):
        raise PermissionError("OAuth identity or resource mismatch")
    return subject, client


def connect_db():
    import psycopg
    path = Path(os.environ.get("LIFE_DATABASE_URL_FILE", "/run/life-mcp/db.dsn"))
    if not path.is_file():
        raise RuntimeError("Trusted database credential mount missing")
    dsn = path.read_text().strip()
    if not dsn:
        raise RuntimeError("Empty trusted database credential")
    return psycopg.connect(dsn,connect_timeout=6)


def provisioned_workspaces(token) -> dict:
    subject, client = trusted_identity(token)
    with connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT life.oauth_register_login(%s,%s)",(subject,client))
            approved=bool(cur.fetchone()[0])
            cur.execute("SELECT workspace_key,canonical_path,lifecycle_state "
                        "FROM life.oauth_workspaces(%s,%s)",(subject,client))
            rows=cur.fetchall()
    return {
        "contract": "life.oauth.identity.v1",
        "actor_fingerprint": sha256(subject.encode()).hexdigest()[:16],
        "approved":approved,
        "authorized_workspaces":[
            {"workspace_key":key,"canonical_path":path,"lifecycle_state":state}
            for key,path,state in rows],
        "status":"READY" if approved else "PENDING_OWNER_APPROVAL",
        "tokens_or_secrets_exposed":False,
    }


def workspace_context(token, *, workspace_key: str,
                      query: str = "", limit: int = 5) -> dict:
    subject,client=trusted_identity(token)
    if not workspace_key or len(workspace_key)>128:
        raise ValueError("A canonical workspace_key is required")
    if limit<1 or limit>10 or len(query)>200:
        raise ValueError("Query outside approved bounds")
    with connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT workspace_key FROM life.oauth_workspaces(%s,%s) "
                        "WHERE workspace_key=%s",(subject,client,workspace_key))
            if cur.fetchone() is None:
                raise PermissionError("No grant for requested LIFE workspace")
            cur.execute("SELECT version,summary,next_action,digest,evidence_status "
                        "FROM life.oauth_latest_handoff(%s,%s,%s)",
                        (subject,client,workspace_key))
            handoff=cur.fetchone()
            cur.execute("SELECT category,epistemic_state,summary,evidence_refs,"
                        "recorded_at FROM life.oauth_recent_activity(%s,%s,%s,%s)",
                        (subject,client,workspace_key,limit))
            activity=cur.fetchall()
            excerpts=[]
            if query.strip():
                cur.execute("SELECT source_name,drive_file_id,drive_version,"
                            "ordinal,excerpt,source_sha256 "
                            "FROM life.oauth_search_documents(%s,%s,%s,%s,%s)",
                            (subject,client,workspace_key,query,limit))
                excerpts=cur.fetchall()
    return {
        "contract":"life.workspace.context.v1",
        "workspace_key":workspace_key,
        "handoff":({"version":handoff[0],"summary":handoff[1],
                    "next_action":handoff[2],"digest":handoff[3],
                    "evidence_status":handoff[4]} if handoff else None),
        "activity":[{"category":r[0],"epistemic_state":r[1],
                     "summary":r[2],"evidence_refs":r[3],
                     "recorded_at":r[4].isoformat()} for r in activity],
        "document_matches":[{"source_name":r[0],"drive_file_id":r[1],
            "drive_version":r[2],"ordinal":r[3],"excerpt":r[4],
            "source_sha256":r[5]} for r in excerpts],
        "source_read_status":"DATABASE_SCOPED_READ",
        "start_full_reinitialized":False,
        "write_performed":False,
    }



def find_context(token, *, query: str, limit: int = 5) -> dict:
    """Search across ONLY OAuth-granted workspaces, including approved descendants."""
    subject, client = trusted_identity(token)
    if not isinstance(query, str) or len(query.strip()) < 2 or len(query) > 200:
        raise ValueError("Search query outside approved bounds")
    if not isinstance(limit, int) or not 1 <= limit <= 10:
        raise ValueError("Search result count outside approved bounds")
    with connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT workspace_key,canonical_path,source_name,drive_file_id,"
                "drive_version,ordinal,excerpt,source_sha256 "
                "FROM life.oauth_find_context(%s,%s,%s,%s)",
                (subject,client,query,limit))
            rows=cur.fetchall()
    return {
        "contract":"life.context.search.v1",
        "scope":"EXPLICIT_AND_INHERITED_AUTHORIZED_WORKSPACES_ONLY",
        "actor_fingerprint":sha256(subject.encode()).hexdigest()[:16],
        "query":query,
        "matches":[{
            "workspace_key":r[0],"canonical_path":r[1],
            "source_name":r[2],"drive_file_id":r[3],
            "drive_version":r[4],"ordinal":r[5],
            "excerpt":r[6],"source_sha256":r[7]
        } for r in rows],
        "write_performed":False,
    }


def start_full_progress(token, *, workspace_key: str, execution_id: str) -> dict:
    subject,client=trusted_identity(token)
    if not workspace_key or not execution_id or len(execution_id)>256:
        raise ValueError("Workspace and trusted execution ID required")
    with connect_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT protocol_version,state,completed_stage,next_stage "
                "FROM life.oauth_start_full_progress(%s,%s,%s,%s)",
                (subject,client,workspace_key,execution_id))
            record=cur.fetchone()
    return {"workspace_key":workspace_key,
            "run":({"protocol":record[0],"state":record[1],
                    "completed_stage":record[2],
                    "next_stage":record[3]} if record else None),
            "status":"FOUND" if record else "NO_VERIFIED_EXECUTION",
            "no_synthetic_checkpoints":True}
