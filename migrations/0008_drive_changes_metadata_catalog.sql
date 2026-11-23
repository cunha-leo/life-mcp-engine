-- LIFE M3.0 Drive Sync persistence. Metadata-only, no tokens or secrets.
-- Applied only after backup and rollback rehearsal. No grants to LIFE readers.
BEGIN;
CREATE TABLE IF NOT EXISTS life.drive_sync_connections (
  connection_key text PRIMARY KEY,
  provider text NOT NULL DEFAULT 'google_drive',
  status text NOT NULL DEFAULT 'UNCONFIGURED',
  cursor_token text,
  last_poll_at timestamptz,
  last_full_scan_at timestamptz,
  failure_reason_code text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (status IN ('UNCONFIGURED','INITIALIZING','ACTIVE','NEEDS_RESCAN','PAUSED','ERROR'))
);
CREATE TABLE IF NOT EXISTS life.drive_sync_nodes (
  connection_key text NOT NULL REFERENCES life.drive_sync_connections(connection_key),
  drive_file_id text NOT NULL,
  drive_parent_id text,
  name text NOT NULL,
  mime_type text NOT NULL,
  drive_version text,
  modified_time timestamptz,
  content_md5 text,
  file_size bigint,
  availability text NOT NULL DEFAULT 'PENDING_RECONCILIATION',
  lifecycle_hint text NOT NULL DEFAULT 'NORMAL',
  workspace_key text REFERENCES life.workspace_registry(workspace_key),
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  last_observed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(connection_key,drive_file_id),
  CHECK (availability IN ('ACTIVE','UNAVAILABLE','TRASHED','PENDING_RECONCILIATION')),
  CHECK (lifecycle_hint IN ('NORMAL','ARCHIVE_PATH'))
);
CREATE INDEX IF NOT EXISTS idx_drive_sync_nodes_workspace
 ON life.drive_sync_nodes(connection_key,workspace_key,availability);
CREATE INDEX IF NOT EXISTS idx_drive_sync_nodes_parent
 ON life.drive_sync_nodes(connection_key,drive_parent_id);
CREATE TABLE IF NOT EXISTS life.drive_sync_events (
  event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  connection_key text NOT NULL REFERENCES life.drive_sync_connections(connection_key),
  drive_file_id text NOT NULL,
  event_kind text NOT NULL,
  before_json jsonb,
  after_json jsonb,
  observed_at timestamptz NOT NULL DEFAULT now(),
  CHECK (event_kind IN ('DISCOVERED','MODIFIED_OR_MOVED','METADATA_REFRESHED',
                        'REMOVED_OR_ACCESS_LOST','RECONCILIATION','ERROR'))
);
CREATE INDEX IF NOT EXISTS idx_drive_sync_events_file
 ON life.drive_sync_events(connection_key,drive_file_id,event_id DESC);
-- Service permissions intentionally not granted. The trusted LIFE gateway
-- must acquire scoped credentials and enforce actor/project authorization.
COMMIT;
