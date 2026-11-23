-- LIFE M4.1: deny-by-default access to personal context for OAuth actors.
-- Only admin can provision grants; the MCP service receives verified token
-- subjects and cannot directly read or write the protected tables.
BEGIN;
CREATE TABLE IF NOT EXISTS life.oauth_actor_workspace_grants (
  actor_sub text NOT NULL CHECK(length(actor_sub) BETWEEN 8 AND 256),
  oauth_client_id text NOT NULL CHECK(length(oauth_client_id) BETWEEN 3 AND 256),
  workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
  permission text NOT NULL DEFAULT 'read' CHECK(permission='read'),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(actor_sub,oauth_client_id,workspace_key)
);
CREATE TABLE IF NOT EXISTS life.oauth_login_requests (
  actor_sub text NOT NULL CHECK(length(actor_sub) BETWEEN 8 AND 256),
  oauth_client_id text NOT NULL CHECK(length(oauth_client_id) BETWEEN 3 AND 256),
  first_seen_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(actor_sub,oauth_client_id)
);
REVOKE ALL ON life.oauth_actor_workspace_grants,
  life.oauth_login_requests FROM PUBLIC;

CREATE OR REPLACE FUNCTION life.oauth_register_login(
  p_subject text,p_client text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
SET search_path TO pg_catalog,life AS $$
BEGIN
  IF length(p_subject)<8 OR length(p_client)<3 OR
     p_client <> 'chatgpt-life' THEN
    RAISE EXCEPTION 'Unapproved OAuth identity';
  END IF;
  INSERT INTO life.oauth_login_requests(actor_sub,oauth_client_id)
  VALUES(p_subject,p_client)
  ON CONFLICT(actor_sub,oauth_client_id)
  DO UPDATE SET last_seen_at=now();
  RETURN EXISTS(SELECT 1 FROM life.oauth_actor_workspace_grants g
     WHERE g.actor_sub=p_subject AND g.oauth_client_id=p_client);
END $$;

CREATE OR REPLACE FUNCTION life.oauth_workspaces(
  p_subject text,p_client text)
RETURNS TABLE(workspace_key text,canonical_path text,lifecycle_state text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $$
 SELECT w.workspace_key,w.canonical_path,w.lifecycle_state
 FROM life.workspace_registry w
 JOIN life.oauth_actor_workspace_grants g USING(workspace_key)
 WHERE g.actor_sub=p_subject AND g.oauth_client_id=p_client
 ORDER BY w.workspace_key
$$;

CREATE OR REPLACE FUNCTION life.oauth_latest_handoff(
  p_subject text,p_client text,p_workspace text)
RETURNS TABLE(version bigint,summary text,next_action text,
  digest text,evidence_status text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $$
 SELECT h.version,h.summary,h.next_action,
        trim(h.checkpoint_digest)::text,h.external_status
 FROM life.workspace_context_handoffs h
 WHERE h.workspace_key=p_workspace
   AND EXISTS(SELECT 1 FROM life.oauth_actor_workspace_grants g
     WHERE g.actor_sub=p_subject AND g.oauth_client_id=p_client
       AND g.workspace_key=p_workspace)
 ORDER BY h.version DESC LIMIT 1
$$;

CREATE OR REPLACE FUNCTION life.oauth_recent_activity(
  p_subject text,p_client text,p_workspace text,p_limit integer DEFAULT 5)
RETURNS TABLE(category text,epistemic_state text,summary text,
    evidence_refs jsonb,recorded_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $$
BEGIN
 IF p_limit<1 OR p_limit>20 THEN
   RAISE EXCEPTION 'History limit out of bounds'; END IF;
 RETURN QUERY
 SELECT a.category,a.epistemic_state,a.summary,a.evidence_refs,a.recorded_at
 FROM life.workspace_activity_journal a
 WHERE a.workspace_key=p_workspace
 AND EXISTS(SELECT 1 FROM life.oauth_actor_workspace_grants g
   WHERE g.actor_sub=p_subject AND g.oauth_client_id=p_client
     AND g.workspace_key=p_workspace)
 ORDER BY a.recorded_at DESC LIMIT p_limit;
END $$;

CREATE OR REPLACE FUNCTION life.oauth_search_documents(
  p_subject text,p_client text,p_workspace text,p_query text,p_limit integer DEFAULT 5)
RETURNS TABLE(source_name text,drive_file_id text,drive_version text,
  ordinal integer,excerpt text,source_sha256 text)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $$
BEGIN
 IF length(trim(p_query))<2 OR length(p_query)>200 OR p_limit<1 OR p_limit>10 THEN
    RAISE EXCEPTION 'Invalid search bounds'; END IF;
 RETURN QUERY
 SELECT d.source_name,s.drive_file_id,s.drive_version,s.ordinal,
        left(s.content,1600),trim(d.source_sha256)::text
 FROM life.workspace_document_segments s
 JOIN life.workspace_document_revisions d
   ON d.drive_file_id=s.drive_file_id AND d.drive_version=s.drive_version
 WHERE d.workspace_key=p_workspace
 AND to_tsvector('simple',s.content) @@ plainto_tsquery('simple',p_query)
 AND EXISTS(SELECT 1 FROM life.oauth_actor_workspace_grants g
   WHERE g.actor_sub=p_subject AND g.oauth_client_id=p_client
     AND g.workspace_key=p_workspace)
 ORDER BY d.indexed_at DESC,s.ordinal ASC LIMIT p_limit;
END $$;

CREATE OR REPLACE FUNCTION life.oauth_start_full_progress(
  p_subject text,p_client text,p_workspace text,p_execution_id text)
RETURNS TABLE(protocol_version text,state text,
  completed_stage bigint,next_stage integer)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $$
 SELECT r.protocol_version,r.state,
        (SELECT count(*) FROM life.workspace_start_full_receipts x
         WHERE x.run_id=r.run_id),
        CASE WHEN (SELECT count(*) FROM life.workspace_start_full_receipts x
         WHERE x.run_id=r.run_id) >=
         CASE WHEN r.protocol_version='v1.5' THEN 11 ELSE 12 END
        THEN NULL ELSE (SELECT count(*)+1 FROM life.workspace_start_full_receipts x
         WHERE x.run_id=r.run_id)::integer END
 FROM life.workspace_start_full_runs r
 WHERE r.workspace_key=p_workspace
   AND r.adapter_id='chatgpt'
   AND r.execution_id=p_execution_id
   AND EXISTS(SELECT 1 FROM life.oauth_actor_workspace_grants g
     WHERE g.actor_sub=p_subject AND g.oauth_client_id=p_client
     AND g.workspace_key=p_workspace)
 LIMIT 1
$$;

REVOKE ALL ON FUNCTION life.oauth_register_login(text,text),
 life.oauth_workspaces(text,text),
 life.oauth_latest_handoff(text,text,text),
 life.oauth_recent_activity(text,text,text,integer),
 life.oauth_search_documents(text,text,text,text,integer),
 life.oauth_start_full_progress(text,text,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.oauth_register_login(text,text),
 life.oauth_workspaces(text,text),
 life.oauth_latest_handoff(text,text,text),
 life.oauth_recent_activity(text,text,text,integer),
 life.oauth_search_documents(text,text,text,text,integer),
 life.oauth_start_full_progress(text,text,text,text)
 TO life_mcp_app;
COMMIT;