-- LIFE M2.9 — Artifact catalog and workspace routing: APPLIED AND VERIFIED IN PRODUCTION ON 2026-11-23
-- Never modify vendor n8n. Apply only with admin DB migration procedure,
-- preflight backup/rollback and verified schema; no automatic execution.
BEGIN;
CREATE TABLE IF NOT EXISTS life.workspace_registry (
    workspace_key text PRIMARY KEY,
    project_id uuid REFERENCES life.projects(project_id),
    logical_key text NOT NULL UNIQUE,
    canonical_drive_folder_id text NOT NULL UNIQUE,
    canonical_path text NOT NULL,
    workspace_kind text NOT NULL,
    parent_workspace_key text REFERENCES life.workspace_registry(workspace_key),
    policy_version text NOT NULL,
    lifecycle_state text NOT NULL DEFAULT 'UNKNOWN',
    status text NOT NULL DEFAULT 'ACTIVE',
    revision bigint NOT NULL DEFAULT 0 CHECK (revision>=0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS life.workspace_artifact_index (
    artifact_id text PRIMARY KEY,
    workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
    drive_file_id text NOT NULL UNIQUE,
    drive_parent_id text NOT NULL,
    revision_ref text NOT NULL,
    sha256 char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    artifact_kind text NOT NULL,
    title text NOT NULL,
    subject text,
    module_ref text,
    lesson_ref text,
    tags jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_refs jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_session_ref text NOT NULL,
    adapter_id text NOT NULL,
    evidence_status text NOT NULL DEFAULT 'VERIFIED_READBACK',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_life_workspace_artifacts
 ON life.workspace_artifact_index(workspace_key, artifact_kind, lesson_ref, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_life_workspace_artifacts_search
 ON life.workspace_artifact_index USING gin(to_tsvector('simple', title || ' ' || coalesce(subject,'')));
-- Existing life_mcp_app ROLE gets no new grants by this draft.
-- Writes must use a dedicated scoped service role with database-level
-- authorization, project membership and CAS, NOT raw user-supplied IDs.
-- Confirm applied source hash and register in life.schema_migrations separately.
COMMIT;




