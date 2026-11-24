-- M4.9: ON CONFLICT(issuer,nonce) requires key columns SELECT.
-- No grant to MCP or n8n readers; writer remains NOLOGIN.
BEGIN;
GRANT SELECT(issuer,nonce) ON life.start_full_approval_nonces TO life_start_full_writer;
DO $$
BEGIN
 IF has_table_privilege('life_n8n_reader','life.start_full_approval_nonces','INSERT')
 OR has_table_privilege('life_mcp_app','life.start_full_approval_nonces','INSERT')
 THEN RAISE EXCEPTION 'Reader unexpectedly has nonce write permissions'; END IF;
END $$;
COMMIT;
