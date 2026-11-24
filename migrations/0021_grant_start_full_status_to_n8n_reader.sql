-- LIFE M4.7b: n8n credential is life_n8n_reader, not life_mcp_app.
-- Read-only function, constant scope core.registry. No table writer grants.
BEGIN;
DO $verify$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='life_n8n_reader' AND rolcanlogin)
  THEN RAISE EXCEPTION 'Expected verified n8n read-only role absent'; END IF;
  IF has_table_privilege('life_n8n_reader','life.workspace_start_full_runs','INSERT')
    OR has_table_privilege('life_n8n_reader','life.workspace_start_full_receipts','INSERT')
  THEN RAISE EXCEPTION 'Unexpected writer privileges for n8n'; END IF;
END $verify$;
GRANT EXECUTE ON FUNCTION life.get_start_full_status_core_scoped()
 TO life_n8n_reader;
COMMIT;
