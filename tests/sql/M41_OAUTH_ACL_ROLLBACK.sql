\set ON_ERROR_STOP on
BEGIN;
INSERT INTO life.oauth_actor_workspace_grants(actor_sub,oauth_client_id,workspace_key)
VALUES ('test-subject-actor-2026','chatgpt-life','core.registry');

SET ROLE life_mcp_app;
SELECT life.oauth_register_login('test-subject-actor-2026','chatgpt-life');
SELECT workspace_key FROM life.oauth_workspaces('test-subject-actor-2026','chatgpt-life');
SELECT version,evidence_status FROM life.oauth_latest_handoff(
 'test-subject-actor-2026','chatgpt-life','core.registry');
DO $check$
BEGIN
 IF EXISTS(SELECT 1 FROM life.oauth_workspaces('another-actor','chatgpt-life'))
 THEN RAISE EXCEPTION 'Other actor enumerated owner workspaces'; END IF;
 IF EXISTS(SELECT 1 FROM life.oauth_latest_handoff(
  'test-subject-actor-2026','chatgpt-life','knowledge.courses'))
 THEN RAISE EXCEPTION 'Unauthorized workspace handoff leaked'; END IF;
 IF EXISTS(SELECT 1 FROM life.oauth_search_documents(
  'test-subject-actor-2026','chatgpt-life','knowledge.courses','movie',5))
 THEN RAISE EXCEPTION 'Unauthorized document data leaked'; END IF;
 IF EXISTS(SELECT 1 FROM life.oauth_recent_activity(
  'test-subject-actor-2026','chatgpt-life','knowledge.courses',5))
 THEN RAISE EXCEPTION 'Unauthorized activity leaked'; END IF;
 RAISE NOTICE 'OAUTH_ACL_DENY_BY_DEFAULT_OK';
END $check$;
RESET ROLE;
ROLLBACK;