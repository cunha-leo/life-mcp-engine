-- LIFE M4.6 Start-Full dedicated writer permissions.
-- No credentials are provisioned and NO LOGIN is enabled by this migration.
-- Must not grant this role to the n8n reader or chat-facing MCP role.
BEGIN;

DO $role$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='life_start_full_writer') THEN
    CREATE ROLE life_start_full_writer NOLOGIN;
  END IF;
END
$role$;

ALTER ROLE life_start_full_writer NOLOGIN;
GRANT USAGE ON SCHEMA life TO life_start_full_writer;
GRANT SELECT ON life.workspace_registry TO life_start_full_writer;
GRANT SELECT, INSERT ON life.workspace_start_full_runs TO life_start_full_writer;
GRANT UPDATE(state,updated_at) ON life.workspace_start_full_runs TO life_start_full_writer;
GRANT SELECT, INSERT ON life.workspace_start_full_receipts TO life_start_full_writer;
GRANT EXECUTE ON FUNCTION life.record_start_full_receipt(
  uuid,smallint,text,text,text,jsonb
) TO life_start_full_writer;

-- No grant to life_mcp_app, n8n or PUBLIC. Service login is a separate
-- operator-provisioned migration after independent identity assurance.
COMMIT;
