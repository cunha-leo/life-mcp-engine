\set ON_ERROR_STOP on
BEGIN;
INSERT INTO life.projects(project_key,domain,scope_manifest_ref,current_policy_version)
VALUES ('__life_m22_smoke_20261122__','integration_test','test://m22/fixture','m22-smoke-v1')
ON CONFLICT(project_key) DO NOTHING;
INSERT INTO life.actors(actor_kind,display_name,external_ref)
VALUES ('system','M2.2 Synthetic Smoke Test','life:m22-smoke-20261122')
ON CONFLICT(actor_kind,external_ref) DO NOTHING;
COMMIT;
