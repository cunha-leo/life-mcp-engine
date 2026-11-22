\set ON_ERROR_STOP on
BEGIN;
-- LIFE MCP R9 · PROPOSTA DE DDL PARA REVISÃO, NÃO EXECUTAR EM PRODUÇÃO
-- Target PostgreSQL 17.12. Esta especificação usa UUID com pg_catalog.gen_random_uuid().
-- M2 exigirá migrações versionadas, permissões, políticas de acesso e teste de restauração.
CREATE SCHEMA IF NOT EXISTS life;

-- BLOCO 1 · IDENTIDADES E PROJETOS
CREATE TABLE life.actors (
 actor_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 actor_kind text NOT NULL CHECK (actor_kind IN ('human','agent','service','system')),
 display_name text NOT NULL,
 external_ref text,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (actor_kind, external_ref)
);
CREATE TABLE life.projects (
 project_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_key text NOT NULL UNIQUE,
 domain text NOT NULL,
 scope_manifest_ref text NOT NULL,
 current_policy_version text NOT NULL,
 lifecycle_state text NOT NULL DEFAULT 'UNKNOWN',
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE life.project_branches (
 branch_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id uuid NOT NULL REFERENCES life.projects(project_id),
 branch_key text NOT NULL,
 parent_branch_id uuid REFERENCES life.project_branches(branch_id),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (project_id,branch_key),
 UNIQUE (branch_id,project_id)
);
CREATE TABLE life.provider_modules (
 module_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 module_key text NOT NULL,
 module_version text NOT NULL,
 provider text NOT NULL,
 surface text NOT NULL,
 manifest jsonb NOT NULL DEFAULT '{}'::jsonb,
 enabled boolean NOT NULL DEFAULT false,
 source_commit text,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(module_key,module_version)
);
CREATE TABLE life.runtime_sessions (
 session_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 external_session_ref text,
 project_id uuid REFERENCES life.projects(project_id),
 branch_id uuid REFERENCES life.project_branches(branch_id),
 module_id uuid REFERENCES life.provider_modules(module_id),
 actor_id uuid REFERENCES life.actors(actor_id),
 provider text NOT NULL,
 surface text NOT NULL,
 adapter_id text,
 execution_id text,
 model_id text,
 identity_confidence text NOT NULL DEFAULT 'unknown',
 started_at timestamptz,
 ended_at timestamptz,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(provider,surface,external_session_ref)
);
CREATE TABLE life.project_states (
 project_id uuid NOT NULL REFERENCES life.projects(project_id),
 branch_id uuid NOT NULL REFERENCES life.project_branches(branch_id),
 state text NOT NULL CHECK (state IN ('UNKNOWN','NEW','IN_PROGRESS','INTERRUPTED','COMPLETED','STALE','FAILED','BLOCKED')),
 revision bigint NOT NULL DEFAULT 0 CHECK(revision>=0),
 last_checkpoint_id uuid,
 updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(project_id,branch_id)
);

-- BLOCO 2 · FONTES / ARTEFATOS / MEMÓRIA
CREATE TABLE life.ingestion_sources (
 source_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 source_key text NOT NULL UNIQUE,
 provider text NOT NULL,
 source_kind text NOT NULL,
 canonical_scope text,
 source_uri text NOT NULL,
 policy_ref text NOT NULL,
 enabled boolean NOT NULL DEFAULT false,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE life.capture_runs (
 capture_run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 source_id uuid NOT NULL REFERENCES life.ingestion_sources(source_id),
 trigger_kind text NOT NULL,
 status text NOT NULL DEFAULT 'PENDING',
 started_at timestamptz NOT NULL DEFAULT now(),
 finished_at timestamptz,
 output_ref text,
 error_code text,
 run_metadata jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE life.artifacts (
 artifact_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 source_id uuid REFERENCES life.ingestion_sources(source_id),
 project_id uuid REFERENCES life.projects(project_id),
 kind text NOT NULL,
 canonical_ref text,
 external_resource_id text,
 classification text NOT NULL DEFAULT 'unclassified',
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(source_id,canonical_ref)
);
CREATE TABLE life.artifact_revisions (
 artifact_revision_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 artifact_id uuid NOT NULL REFERENCES life.artifacts(artifact_id),
 revision_ref text,
 sha256 char(64) NOT NULL,
 size_bytes bigint CHECK(size_bytes>=0),
 captured_at timestamptz NOT NULL DEFAULT now(),
 capture_run_id uuid REFERENCES life.capture_runs(capture_run_id),
 storage_ref text,
 extraction_status text NOT NULL DEFAULT 'UNPROCESSED',
 UNIQUE(artifact_id,sha256)
);
CREATE TABLE life.session_artifacts (
 session_id uuid NOT NULL REFERENCES life.runtime_sessions(session_id),
 artifact_revision_id uuid NOT NULL REFERENCES life.artifact_revisions(artifact_revision_id),
 relation_type text NOT NULL DEFAULT 'captured_from',
 PRIMARY KEY(session_id,artifact_revision_id)
);
CREATE TABLE life.ingestion_checkpoints (
 source_id uuid PRIMARY KEY REFERENCES life.ingestion_sources(source_id),
 cursor_value text,
 last_capture_run_id uuid REFERENCES life.capture_runs(capture_run_id),
 last_success_at timestamptz,
 last_error text,
 revision bigint NOT NULL DEFAULT 0
);
CREATE TABLE life.memory_records (
 memory_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id uuid NOT NULL REFERENCES life.projects(project_id),
 branch_id uuid REFERENCES life.project_branches(branch_id),
 memory_kind text NOT NULL CHECK(memory_kind IN ('fact','decision','hypothesis','pending','constraint','observation','summary')),
 canonical_status text NOT NULL DEFAULT 'CANDIDATE',
 title text NOT NULL,
 current_revision bigint NOT NULL DEFAULT 0,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE life.memory_revisions (
 memory_revision_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 memory_id uuid NOT NULL REFERENCES life.memory_records(memory_id),
 revision bigint NOT NULL,
 body text NOT NULL,
 validation_state text NOT NULL DEFAULT 'PROPOSED',
 supersedes_revision_id uuid REFERENCES life.memory_revisions(memory_revision_id),
 extraction_model text,
 confidence numeric(5,4),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(memory_id,revision)
);
CREATE TABLE life.memory_evidence (
 memory_revision_id uuid NOT NULL REFERENCES life.memory_revisions(memory_revision_id),
 artifact_revision_id uuid NOT NULL REFERENCES life.artifact_revisions(artifact_revision_id),
 locator text,
 PRIMARY KEY(memory_revision_id,artifact_revision_id)
);
CREATE TABLE life.recovery_packages (
 recovery_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 recovery_key text NOT NULL UNIQUE,
 project_id uuid NOT NULL REFERENCES life.projects(project_id),
 predecessor_id uuid REFERENCES life.recovery_packages(recovery_id),
 artifact_revision_id uuid REFERENCES life.artifact_revisions(artifact_revision_id),
 manifest_sha256 char(64),
 status text NOT NULL DEFAULT 'REGISTERED',
 created_at timestamptz NOT NULL DEFAULT now()
);

-- BLOCO 3 · ATIVIDADES / PROVAS / CONTINUIDADE
CREATE TABLE life.operations (
 operation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 correlation_id uuid NOT NULL,
 project_id uuid REFERENCES life.projects(project_id),
 branch_id uuid REFERENCES life.project_branches(branch_id),
 initiator_actor_id uuid REFERENCES life.actors(actor_id),
 executor_actor_id uuid REFERENCES life.actors(actor_id),
 authorizer_actor_id uuid REFERENCES life.actors(actor_id),
 session_id uuid REFERENCES life.runtime_sessions(session_id),
 module_id uuid REFERENCES life.provider_modules(module_id),
 operation_kind text NOT NULL,
 status text NOT NULL DEFAULT 'PENDING',
 request_key text UNIQUE,
 policy_version text,
 started_at timestamptz NOT NULL DEFAULT now(),
 ended_at timestamptz
);
CREATE TABLE life.operation_steps (
 step_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 operation_id uuid NOT NULL REFERENCES life.operations(operation_id),
 step_order integer NOT NULL CHECK(step_order>=0),
 step_kind text NOT NULL,
 status text NOT NULL DEFAULT 'PENDING',
 started_at timestamptz,
 ended_at timestamptz,
 error_code text,
 UNIQUE(operation_id,step_order)
);
CREATE TABLE life.activity_events (
 event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 operation_id uuid REFERENCES life.operations(operation_id),
 correlation_id uuid NOT NULL,
 event_type text NOT NULL,
 idempotency_key text NOT NULL UNIQUE,
 actor_id uuid REFERENCES life.actors(actor_id),
 session_id uuid REFERENCES life.runtime_sessions(session_id),
 occurred_at timestamptz NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT now(),
 payload jsonb NOT NULL DEFAULT '{}'::jsonb,
 evidence_status text NOT NULL DEFAULT 'UNVERIFIED'
);
CREATE TABLE life.operation_artifacts (
 operation_id uuid NOT NULL REFERENCES life.operations(operation_id),
 artifact_revision_id uuid NOT NULL REFERENCES life.artifact_revisions(artifact_revision_id),
 action text NOT NULL CHECK(action IN ('READ','CREATE','UPDATE','DELETE','ROUTE','EXPORT','VERIFY')),
 PRIMARY KEY(operation_id,artifact_revision_id,action)
);
CREATE TABLE life.evidence_records (
 evidence_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 operation_id uuid REFERENCES life.operations(operation_id),
 step_id uuid REFERENCES life.operation_steps(step_id),
 artifact_revision_id uuid REFERENCES life.artifact_revisions(artifact_revision_id),
 evidence_kind text NOT NULL,
 evidence_ref text NOT NULL,
 sha256 char(64),
 verification_status text NOT NULL DEFAULT 'UNVERIFIED',
 verified_at timestamptz,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE life.checkpoints (
 checkpoint_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id uuid NOT NULL REFERENCES life.projects(project_id),
 branch_id uuid NOT NULL REFERENCES life.project_branches(branch_id),
 operation_id uuid REFERENCES life.operations(operation_id),
 state_revision bigint NOT NULL,
 status text NOT NULL DEFAULT 'PROPOSED',
 summary text NOT NULL,
 next_action text,
 evidence_id uuid REFERENCES life.evidence_records(evidence_id),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(project_id,branch_id,state_revision)
);
ALTER TABLE life.project_states ADD CONSTRAINT fk_state_last_checkpoint
 FOREIGN KEY(last_checkpoint_id) REFERENCES life.checkpoints(checkpoint_id);

-- BLOCO 4 · FONTE CANÔNICA / RECONCILIAÇÃO
CREATE TABLE life.canonical_destinations (
 destination_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id uuid REFERENCES life.projects(project_id),
 information_kind text NOT NULL,
 resource_ref text NOT NULL,
 section_selector text,
 write_policy_ref text NOT NULL,
 authoritative boolean NOT NULL DEFAULT true,
 enabled boolean NOT NULL DEFAULT false,
 UNIQUE(project_id,information_kind,resource_ref,section_selector)
);
CREATE TABLE life.documentation_sync_jobs (
 sync_job_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 operation_id uuid NOT NULL REFERENCES life.operations(operation_id),
 destination_id uuid NOT NULL REFERENCES life.canonical_destinations(destination_id),
 source_revision_id uuid REFERENCES life.artifact_revisions(artifact_revision_id),
 expected_revision_ref text,
 applied_revision_ref text,
 status text NOT NULL DEFAULT 'PROPOSED',
 requested_at timestamptz NOT NULL DEFAULT now(),
 authorized_at timestamptz,
 applied_at timestamptz,
 verified_at timestamptz,
 last_error text,
 idempotency_key text NOT NULL UNIQUE
);
CREATE TABLE life.authorization_decisions (
 authorization_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 operation_id uuid NOT NULL REFERENCES life.operations(operation_id),
 actor_id uuid REFERENCES life.actors(actor_id),
 policy_version text NOT NULL,
 resource_ref text NOT NULL,
 action text NOT NULL,
 decision text NOT NULL CHECK(decision IN ('ALLOW','DENY','REQUIRE_APPROVAL')),
 reason_code text,
 decided_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE life.outbox_messages (
 outbox_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 operation_id uuid REFERENCES life.operations(operation_id),
 topic text NOT NULL,
 payload jsonb NOT NULL,
 status text NOT NULL DEFAULT 'PENDING',
 attempts integer NOT NULL DEFAULT 0,
 created_at timestamptz NOT NULL DEFAULT now(),
 delivered_at timestamptz
);

-- BLOCO 5 · TELEMETRIA (OBSERVAÇÕES, NÃO PROVA DE DISPONIBILIDADE CONTÍNUA)
CREATE TABLE life.service_observations (
 observation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 service_key text NOT NULL,
 probe_kind text NOT NULL,
 observed_at timestamptz NOT NULL DEFAULT now(),
 status text NOT NULL CHECK(status IN ('UP','DOWN','DEGRADED','UNKNOWN')),
 latency_ms integer CHECK(latency_ms>=0),
 evidence_ref text
);

-- ÍNDICES DE CONSULTA
CREATE INDEX idx_events_correlation_time ON life.activity_events(correlation_id,occurred_at DESC);
CREATE INDEX idx_events_operation_time ON life.activity_events(operation_id,recorded_at DESC);
CREATE INDEX idx_operations_project_time ON life.operations(project_id,started_at DESC);
CREATE INDEX idx_steps_operation_status ON life.operation_steps(operation_id,status);
CREATE INDEX idx_artifact_revisions_artifact_time ON life.artifact_revisions(artifact_id,captured_at DESC);
CREATE INDEX idx_memory_project_kind ON life.memory_records(project_id,memory_kind,canonical_status);
CREATE INDEX idx_memory_revisions_memory_time ON life.memory_revisions(memory_id,created_at DESC);
CREATE INDEX idx_sync_status_requested ON life.documentation_sync_jobs(status,requested_at);
CREATE INDEX idx_capture_source_started ON life.capture_runs(source_id,started_at DESC);
CREATE INDEX idx_observations_service_time ON life.service_observations(service_key,observed_at DESC);
-- FUTURO: PostgreSQL FTS em revisões redigidas; pgvector SOMENTE após prova de necessidade.

CREATE TABLE life.schema_migrations (version text PRIMARY KEY, source_sha256 char(64) NOT NULL, applied_at timestamptz NOT NULL DEFAULT now());
INSERT INTO life.schema_migrations(version,source_sha256) VALUES ('M2-R9-INITIAL-2026-11-22','cce9576ced2f053578efd7993740323ffd1c7acb50b484ad60922356f111f95e');
COMMIT;
