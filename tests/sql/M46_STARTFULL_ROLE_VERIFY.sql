-- Read-only assertion of M4.6 identity separation, no mutations.
DO $verify$
BEGIN
  IF NOT EXISTS (
     SELECT 1 FROM pg_roles WHERE rolname = 'life_start_full_writer'
       AND rolcanlogin IS FALSE
  ) THEN RAISE EXCEPTION 'Start-Full NOLOGIN writer not found'; END IF;
  IF NOT has_table_privilege('life_start_full_writer',
         'life.workspace_start_full_runs','SELECT')
     OR NOT has_table_privilege('life_start_full_writer',
         'life.workspace_start_full_runs','INSERT')
     OR NOT has_table_privilege('life_start_full_writer',
         'life.workspace_start_full_receipts','INSERT')
     OR NOT has_function_privilege('life_start_full_writer',
         'life.record_start_full_receipt(uuid,smallint,text,text,text,jsonb)','EXECUTE')
  THEN RAISE EXCEPTION 'Start-Full writer missing minimum privileges'; END IF;
  IF has_table_privilege('life_mcp_app',
         'life.workspace_start_full_runs','INSERT')
     OR has_table_privilege('life_mcp_app',
         'life.workspace_start_full_receipts','INSERT')
  THEN RAISE EXCEPTION 'Reader role unexpectedly can write Start-Full'; END IF;
  IF EXISTS (
    SELECT 1 FROM pg_auth_members m
    JOIN pg_roles parent ON parent.oid=m.roleid
    WHERE parent.rolname='life_start_full_writer'
  ) THEN RAISE EXCEPTION 'Start-Full writer is already delegated'; END IF;
END $verify$;
SELECT 'M46_WRITER_ROLE_ISOLATION_VERIFIED' AS result;
