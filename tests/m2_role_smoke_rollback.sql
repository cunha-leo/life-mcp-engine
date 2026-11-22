\set ON_ERROR_STOP on
BEGIN;
INSERT INTO life.projects(project_key,domain,scope_manifest_ref,current_policy_version)
VALUES ('__m2_smoketest_rollback__','test','test://rollback','test-v1');
SET LOCAL ROLE life_mcp_app;
INSERT INTO life.operations(correlation_id,project_id,operation_kind,status,request_key)
SELECT gen_random_uuid(),project_id,'SMOKE_TEST','RECORDED','smoke-test-m2-rollback'
FROM life.projects WHERE project_key='__m2_smoketest_rollback__';
INSERT INTO life.activity_events(operation_id,correlation_id,event_type,idempotency_key,occurred_at,payload)
SELECT operation_id,correlation_id,'SMOKE_TEST','smoke-event-m2-rollback',now(),'{}'::jsonb
FROM life.operations WHERE request_key='smoke-test-m2-rollback';
SELECT count(*) AS test_events_written FROM life.activity_events WHERE idempotency_key='smoke-event-m2-rollback';
ROLLBACK;
