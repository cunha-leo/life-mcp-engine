-- M2.1 access boundary; run as database administrator.
BEGIN;
GRANT USAGE ON SCHEMA life TO life_mcp_app;
GRANT SELECT ON TABLE
 life.schema_migrations, life.projects, life.project_branches,
 life.project_states, life.checkpoints, life.actors, life.runtime_sessions,
 life.operations, life.operation_steps, life.activity_events
 TO life_mcp_app;
GRANT INSERT ON TABLE life.operations, life.operation_steps, life.activity_events TO life_mcp_app;
-- No UPDATE, DELETE, TRUNCATE, DDL or document modification rights.
-- Authorization / project creation remain privileged administrative workflows.
COMMIT;
