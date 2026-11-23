\set ON_ERROR_STOP on
BEGIN;
DELETE FROM life.activity_events WHERE idempotency_key='m22-smoke-event-20261122';
DELETE FROM life.operations WHERE request_key='m22-smoke-request-20261122';
DELETE FROM life.actors WHERE actor_kind='system' AND external_ref='life:m22-smoke-20261122';
DELETE FROM life.projects WHERE project_key='__life_m22_smoke_20261122__';
COMMIT;
