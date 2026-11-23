-- LIFE M3.9: automatic, source-scoped document content indexing.
-- Only an internal administrator/verified ingest role may write document bodies.
-- This does not initialize workspace Project State nor grant any chat user access.
BEGIN;

CREATE TABLE IF NOT EXISTS life.workspace_document_revisions (
  drive_file_id text NOT NULL,
  drive_version text NOT NULL,
  workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
  source_name text NOT NULL,
  source_mime text NOT NULL,
  source_bytes bigint NOT NULL CHECK(source_bytes > 0 AND source_bytes <= 52428800),
  source_sha256 char(64) NOT NULL CHECK(source_sha256 ~ '^[a-f0-9]{64}$'),
  extracted_sha256 char(64) NOT NULL CHECK(extracted_sha256 ~ '^[a-f0-9]{64}$'),
  segment_count integer NOT NULL CHECK(segment_count > 0 AND segment_count <= 10000),
  status text NOT NULL DEFAULT 'VERIFIED_CONTENT'
    CHECK(status IN ('VERIFIED_CONTENT')),
  indexed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(drive_file_id,drive_version)
);

CREATE TABLE IF NOT EXISTS life.workspace_document_segments (
  drive_file_id text NOT NULL,
  drive_version text NOT NULL,
  ordinal integer NOT NULL CHECK(ordinal>=1),
  segment_sha256 char(64) NOT NULL CHECK(segment_sha256 ~ '^[a-f0-9]{64}$'),
  content text NOT NULL CHECK(length(content)>0 AND length(content)<=18000),
  PRIMARY KEY(drive_file_id,drive_version,ordinal),
  FOREIGN KEY(drive_file_id,drive_version)
     REFERENCES life.workspace_document_revisions(drive_file_id,drive_version)
     ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS workspace_document_segments_search_idx
ON life.workspace_document_segments USING gin(to_tsvector('simple',content));

CREATE TABLE IF NOT EXISTS life.workspace_document_ingest_failures (
  drive_file_id text NOT NULL,
  drive_version text NOT NULL,
  reason_code text NOT NULL,
  attempt_count integer NOT NULL DEFAULT 1 CHECK(attempt_count BETWEEN 1 AND 100000),
  retry_at timestamptz NOT NULL DEFAULT now(),
  quarantine boolean NOT NULL DEFAULT false,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(drive_file_id,drive_version)
);

-- Select the closest nested canonical workspace, not the broad parent.
-- Traversal is limited to already observed LIVE Drive nodes; unknown location
-- and UNKNOWN ownership never produce guessed workspace assignments.
CREATE OR REPLACE FUNCTION life.pending_workspace_documents(p_limit integer DEFAULT 20)
RETURNS TABLE(drive_file_id text,drive_version text,source_name text,
              source_mime text,workspace_key text,source_bytes bigint)
LANGUAGE plpgsql STABLE SECURITY INVOKER
SET search_path TO pg_catalog,life AS $life$
BEGIN
 IF p_limit<1 OR p_limit>100 THEN
   RAISE EXCEPTION 'Invalid document batch size';
 END IF;
 RETURN QUERY
 WITH RECURSIVE candidates AS (
  SELECT n.drive_file_id AS fid,n.drive_parent_id AS parent_id,
         n.name AS fname,n.mime_type AS mime,
         n.drive_version AS revision,n.file_size AS bytes,n.last_observed_at
  FROM life.drive_sync_nodes n
  WHERE n.connection_key='life-google-drive-primary'
    AND n.availability='ACTIVE' AND n.drive_version IS NOT NULL
    AND length(n.drive_version) > 0 AND n.file_size BETWEEN 1 AND 52428800
    AND ((n.mime_type='text/markdown' AND lower(n.name) LIKE '%.md')
      OR (n.mime_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
          AND lower(n.name) LIKE '%.docx'))
 ), ancestry AS (
  SELECT c.fid,c.parent_id AS ancestor,0 AS depth FROM candidates c
  UNION ALL
  SELECT a.fid,p.drive_parent_id,a.depth+1
  FROM ancestry a JOIN life.drive_sync_nodes p
     ON p.drive_file_id=a.ancestor
    AND p.connection_key='life-google-drive-primary'
  WHERE a.depth < 32 AND p.availability='ACTIVE'
 ), scoped AS (
  SELECT DISTINCT ON(c.fid)
   c.fid,c.revision,c.fname,c.mime,w.workspace_key,c.bytes,c.last_observed_at
  FROM candidates c
  JOIN ancestry a ON a.fid=c.fid
  JOIN life.workspace_registry w ON w.canonical_drive_folder_id=a.ancestor
  ORDER BY c.fid,a.depth ASC
 )
 SELECT s.fid,s.revision,s.fname,s.mime,s.workspace_key,s.bytes
 FROM scoped s
 LEFT JOIN life.workspace_document_revisions d
   ON d.drive_file_id=s.fid AND d.drive_version=s.revision
 LEFT JOIN life.workspace_document_ingest_failures f
   ON f.drive_file_id=s.fid AND f.drive_version=s.revision
 WHERE d.drive_file_id IS NULL
   AND (f.drive_file_id IS NULL OR (NOT f.quarantine AND f.retry_at <= now()))
 ORDER BY s.last_observed_at DESC,s.fid LIMIT p_limit;
END
$life$;

REVOKE ALL ON life.workspace_document_revisions,
 life.workspace_document_segments,life.workspace_document_ingest_failures FROM PUBLIC;
REVOKE ALL ON FUNCTION life.pending_workspace_documents(integer) FROM PUBLIC;
-- No GRANT to ChatGPT/n8n reader roles: private course and Word content must
-- be exposed only by a later authenticated per-workspace read contract.

CREATE OR REPLACE FUNCTION life.workspace_document_ingest_status_scoped()
RETURNS TABLE(document_revisions bigint,document_segments bigint,
              failed_candidates bigint)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $life$
SELECT
 (SELECT count(*) FROM life.workspace_document_revisions),
 (SELECT count(*) FROM life.workspace_document_segments),
 (SELECT count(*) FROM life.workspace_document_ingest_failures
  WHERE NOT quarantine)
$life$;
REVOKE ALL ON FUNCTION life.workspace_document_ingest_status_scoped() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.workspace_document_ingest_status_scoped() TO life_n8n_reader;

COMMIT;