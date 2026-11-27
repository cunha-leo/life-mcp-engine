-- LIFE M5.6 — authenticated inherited workspace search; no global access.
BEGIN;
SET LOCAL lock_timeout='10s';
SET LOCAL statement_timeout='120s';
SELECT pg_advisory_xact_lock(88213349);

-- Fix legacy registry parent pointers only when confirmed by Drive mirror.
UPDATE life.workspace_registry w
SET parent_workspace_key=p.workspace_key, updated_at=now()
FROM life.drive_sync_nodes d
JOIN life.workspace_registry p ON p.canonical_drive_folder_id=d.drive_parent_id
WHERE d.connection_key='life-google-drive-primary'
  AND d.drive_file_id=w.canonical_drive_folder_id
  AND w.workspace_key IN (
    'knowledge.exploration.automation','knowledge.exploration.mkd',
    'knowledge.exploration.systems',
    'ventures.upexflow.projects','ventures.upexflow.products')
  AND w.parent_workspace_key IS DISTINCT FROM p.workspace_key;

-- Read permission inherits ONLY from an explicitly granted verified ancestor.
-- No implicit grant to an unrelated workspace. Metadata-only scopes cannot return content.
CREATE OR REPLACE FUNCTION life.oauth_workspace_allowed(
 p_subject text, p_client text, p_workspace text)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO 'pg_catalog','life'
AS $fn$
WITH RECURSIVE ancestry AS (
 SELECT w.workspace_key,w.parent_workspace_key,w.status,0 AS depth,
        ARRAY[w.workspace_key] AS visited
 FROM life.workspace_registry w WHERE w.workspace_key=p_workspace
 UNION ALL
 SELECT parent.workspace_key,parent.parent_workspace_key,parent.status,
        a.depth+1,a.visited||parent.workspace_key
 FROM ancestry a
 JOIN life.workspace_registry parent ON parent.workspace_key=a.parent_workspace_key
 WHERE a.depth<32 AND NOT parent.workspace_key=ANY(a.visited)
)
SELECT EXISTS (
 SELECT 1 FROM ancestry a JOIN life.oauth_actor_workspace_grants g
   ON g.workspace_key=a.workspace_key
 WHERE g.actor_sub=p_subject AND g.oauth_client_id=p_client
   AND g.permission='read'
   AND NOT EXISTS(SELECT 1 FROM ancestry blocked WHERE blocked.status<>'ACTIVE')
);
$fn$;
REVOKE ALL ON FUNCTION life.oauth_workspace_allowed(text,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.oauth_workspace_allowed(text,text,text) TO life_mcp_app;

CREATE OR REPLACE FUNCTION life.oauth_workspaces(p_subject text,p_client text)
RETURNS TABLE(workspace_key text,canonical_path text,lifecycle_state text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO 'pg_catalog','life'
AS $fn$
SELECT w.workspace_key,w.canonical_path,w.lifecycle_state
FROM life.workspace_registry w
WHERE w.status='ACTIVE'
AND life.oauth_workspace_allowed(p_subject,p_client,w.workspace_key)
ORDER BY w.canonical_path;
$fn$;

CREATE OR REPLACE FUNCTION life.oauth_latest_handoff(p_subject text,p_client text,p_workspace text)
RETURNS TABLE(version bigint,summary text,next_action text,digest text,evidence_status text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO 'pg_catalog','life'
AS $fn$
SELECT h.version,h.summary,h.next_action,
       trim(h.checkpoint_digest)::text,h.external_status
FROM life.workspace_context_handoffs h
WHERE h.workspace_key=p_workspace
  AND life.oauth_workspace_allowed(p_subject,p_client,p_workspace)
ORDER BY h.version DESC LIMIT 1;
$fn$;

CREATE OR REPLACE FUNCTION life.oauth_recent_activity(
 p_subject text,p_client text,p_workspace text,p_limit integer DEFAULT 5)
RETURNS TABLE(category text,epistemic_state text,summary text,
 evidence_refs jsonb,recorded_at timestamptz)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path TO 'pg_catalog','life'
AS $fn$
BEGIN
 IF p_limit<1 OR p_limit>20 THEN RAISE EXCEPTION 'History limit out of bounds'; END IF;
 RETURN QUERY
 SELECT a.category,a.epistemic_state,a.summary,a.evidence_refs,a.recorded_at
 FROM life.workspace_activity_journal a
 WHERE a.workspace_key=p_workspace
 AND life.oauth_workspace_allowed(p_subject,p_client,p_workspace)
 ORDER BY a.recorded_at DESC LIMIT p_limit;
END;
$fn$;

CREATE OR REPLACE FUNCTION life.oauth_search_documents(
 p_subject text,p_client text,p_workspace text,p_query text,p_limit integer DEFAULT 5)
RETURNS TABLE(source_name text,drive_file_id text,drive_version text,
 ordinal integer,excerpt text,source_sha256 text)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path TO 'pg_catalog','life'
AS $fn$
BEGIN
 IF length(trim(p_query))<2 OR length(p_query)>200 OR p_limit<1 OR p_limit>10 THEN
   RAISE EXCEPTION 'Invalid search bounds'; END IF;
 IF NOT life.oauth_workspace_allowed(p_subject,p_client,p_workspace) THEN
   RETURN;
 END IF;
 RETURN QUERY
 SELECT d.source_name,s.drive_file_id,s.drive_version,s.ordinal,
        left(s.content,1600),trim(d.source_sha256)::text
 FROM life.workspace_document_segments s
 JOIN life.workspace_document_revisions d
 ON d.drive_file_id=s.drive_file_id AND d.drive_version=s.drive_version
 WHERE d.workspace_key=p_workspace
 AND (to_tsvector('simple',s.content) @@ plainto_tsquery('simple',p_query)
      OR lower(d.source_name) LIKE '%'||lower(trim(p_query))||'%')
 ORDER BY d.indexed_at DESC,s.ordinal ASC LIMIT p_limit;
END;
$fn$;

CREATE OR REPLACE FUNCTION life.oauth_start_full_progress(
 p_subject text,p_client text,p_workspace text,p_execution_id text)
RETURNS TABLE(protocol_version text,state text,completed_stage bigint,next_stage integer)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO 'pg_catalog','life'
AS $fn$
SELECT r.protocol_version,r.state,
 (SELECT count(*) FROM life.workspace_start_full_receipts x WHERE x.run_id=r.run_id),
 CASE WHEN (SELECT count(*) FROM life.workspace_start_full_receipts x WHERE x.run_id=r.run_id)>=
   CASE WHEN r.protocol_version='v1.5' THEN 11 ELSE 12 END
 THEN NULL ELSE (SELECT count(*)+1 FROM life.workspace_start_full_receipts x
 WHERE x.run_id=r.run_id)::integer END
FROM life.workspace_start_full_runs r
WHERE r.workspace_key=p_workspace
 AND r.adapter_id='chatgpt'
 AND r.execution_id=p_execution_id
 AND life.oauth_workspace_allowed(p_subject,p_client,p_workspace)
LIMIT 1;
$fn$;

CREATE OR REPLACE FUNCTION life.oauth_find_context(
 p_subject text,p_client text,p_query text,p_limit integer DEFAULT 5)
RETURNS TABLE(workspace_key text,canonical_path text,source_name text,
 drive_file_id text,drive_version text,ordinal integer,
 excerpt text,source_sha256 text)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path TO 'pg_catalog','life'
AS $fn$
BEGIN
 IF length(trim(p_query))<2 OR length(p_query)>200 OR p_limit<1 OR p_limit>10 THEN
   RAISE EXCEPTION 'Invalid global query bounds';
 END IF;
 RETURN QUERY
 SELECT w.workspace_key,w.canonical_path,d.source_name,
        s.drive_file_id,s.drive_version,s.ordinal,
        left(s.content,1400),trim(d.source_sha256)::text
 FROM life.workspace_document_segments s
 JOIN life.workspace_document_revisions d
 ON d.drive_file_id=s.drive_file_id AND d.drive_version=s.drive_version
 JOIN life.workspace_registry w ON w.workspace_key=d.workspace_key
 WHERE life.oauth_workspace_allowed(p_subject,p_client,w.workspace_key)
   AND (to_tsvector('simple',s.content) @@ plainto_tsquery('simple',p_query)
        OR lower(d.source_name) LIKE '%'||lower(trim(p_query))||'%'
        OR lower(w.canonical_path) LIKE '%'||lower(trim(p_query))||'%')
 ORDER BY (CASE WHEN lower(d.source_name) LIKE '%'||lower(trim(p_query))||'%' THEN 0
                WHEN lower(w.canonical_path) LIKE '%'||lower(trim(p_query))||'%' THEN 1
                ELSE 2 END), d.indexed_at DESC,s.ordinal ASC
 LIMIT p_limit;
END;
$fn$;
REVOKE ALL ON FUNCTION life.oauth_find_context(text,text,text,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.oauth_find_context(text,text,text,integer) TO life_mcp_app;

COMMIT;
