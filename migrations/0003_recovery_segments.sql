-- LIFE M2.4: structured Recovery segments. Apply as privileged administrator.
-- This migration is idempotent in DDL; register version after validation.
BEGIN;
CREATE TABLE IF NOT EXISTS life.artifact_segments (
    segment_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    artifact_revision_id uuid NOT NULL REFERENCES life.artifact_revisions(artifact_revision_id),
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    heading text NOT NULL,
    category text NOT NULL,
    content text NOT NULL,
    segment_sha256 char(64) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (artifact_revision_id, ordinal)
);
CREATE INDEX IF NOT EXISTS idx_recovery_segments_revision
  ON life.artifact_segments(artifact_revision_id,ordinal);
CREATE INDEX IF NOT EXISTS idx_recovery_segments_search
  ON life.artifact_segments USING gin(to_tsvector('simple',content));
-- IMPORTANT: no application-role SELECT, INSERT, UPDATE or DELETE on the new table.
-- Privileged manual ingestion only until authenticated MCP + RLS exists.
-- Compute SHA-256 of this SQL file, and supply it through psql -v migration_sha=<hash>.
INSERT INTO life.schema_migrations(version,source_sha256)
VALUES ('M2.4-RECOVERY-SEGMENTS-2026-11-22', :'migration_sha')
ON CONFLICT(version) DO NOTHING;
COMMIT;
