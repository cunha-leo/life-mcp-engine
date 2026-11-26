-- LIFE M5.5 — discovery and content indexing across canonical workspaces.
-- Prerequisites: exact Drive IDs verified; full database backup/restoration; admin-only apply.
BEGIN;
SET LOCAL lock_timeout='10s';
SET LOCAL statement_timeout='120s';
SELECT pg_advisory_xact_lock(88213348);

INSERT INTO life.workspace_registry
(workspace_key,logical_key,canonical_drive_folder_id,canonical_path,workspace_kind,parent_workspace_key,policy_version,lifecycle_state,status)
VALUES
('knowledge.exploration','knowledge.exploration','18R6q3n8EK-y2boVR7eTQkYdk3RR1hjoB','LIFE/03-Knowledge/Exploration','exploration_root',NULL,'M5.5','KNOWN','ACTIVE'),
('knowledge.abstracted','knowledge.abstracted','1oNPmei7oGZcDYR7JL53UPb_Xz2zHLUKF','LIFE/03-Knowledge/Abstracted','abstracted',NULL,'M5.5','KNOWN','ACTIVE'),
('knowledge.ai_tooling','knowledge.ai_tooling','1uxuZcYOyZLmtX8dBYtAlCQINefchkOW9','LIFE/03-Knowledge/AI-Tooling','ai_tooling',NULL,'M5.5','KNOWN','METADATA_ONLY'),
('knowledge.formal_education.in_progress','knowledge.formal_education.in_progress','19vzawThjPz67qdvcdX9d-SChbNJyqHUX','LIFE/03-Knowledge/Formal-Education/In-Progress','education_group','knowledge.formal_education','M5.5','KNOWN','ACTIVE'),
('knowledge.formal_education.completed','knowledge.formal_education.completed','1sKgauZ_NbcQdnZN4KXLEcImC2ICRtxtv','LIFE/03-Knowledge/Formal-Education/Completed','education_group','knowledge.formal_education','M5.5','KNOWN','ACTIVE'),
('knowledge.formal_education.previous','knowledge.formal_education.previous','1Ua0d2qvkd3tcda6dZY6st1vjjBuNI2ot','LIFE/03-Knowledge/Formal-Education/Previous','education_group','knowledge.formal_education','M5.5','KNOWN','ACTIVE'),
('ventures.upexflow.hub.commercial','ventures.upexflow.hub.commercial','1n1BNkliI0mh9eiFkBYHJwkT1RdyhPMyD','LIFE/04-Ventures/UpexFlow/Hub/01-Comercial','hub_area','ventures.upexflow.hub','M5.5','KNOWN','ACTIVE'),
('ventures.upexflow.hub.site','ventures.upexflow.hub.site','1LmaJPfUU_dkT5fZuL0ZbMdam-iJ--t-c','LIFE/04-Ventures/UpexFlow/Hub/02-Construcao-do-Site','hub_area','ventures.upexflow.hub','M5.5','KNOWN','ACTIVE'),
('ventures.upexflow.hub.projects','ventures.upexflow.hub.projects','1v_RGysoX0XMUysxbi9eu7VlVRnBaz1rM','LIFE/04-Ventures/UpexFlow/Hub/03-Projetos','hub_projects','ventures.upexflow.hub','M5.5','KNOWN','ACTIVE'),
('ventures.upexflow.hub.projects.upexnote','ventures.upexflow.hub.projects.upexnote','1mVzDkbT2kAAY3rNNqThxk2NBPH38Ej1p','LIFE/04-Ventures/UpexFlow/Hub/03-Projetos/UpexNote','product','ventures.upexflow.hub.projects','M5.5','KNOWN','ACTIVE')
ON CONFLICT (workspace_key) DO NOTHING;

-- Only the active content-eligible workspaces may enter the text indexer.
-- AI-Tooling may contain terminal session records and credentials: metadata only by default.
CREATE OR REPLACE FUNCTION life.pending_workspace_documents(p_limit integer DEFAULT 20)
RETURNS TABLE(drive_file_id text, drive_version text, source_name text, source_mime text, workspace_key text, source_bytes bigint)
LANGUAGE plpgsql STABLE
SET search_path TO 'pg_catalog', 'life'
AS $fn$
BEGIN
 IF p_limit < 1 OR p_limit > 100 THEN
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
    AND length(n.drive_version)>0 AND n.file_size BETWEEN 1 AND 52428800
    AND ((n.mime_type='text/markdown' AND lower(n.name) LIKE '%.md')
      OR (n.mime_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
          AND lower(n.name) LIKE '%.docx'))
 ), ancestry AS (
  SELECT c.fid,c.parent_id AS ancestor,0 AS depth FROM candidates c
  UNION ALL
  SELECT a.fid,p.drive_parent_id,a.depth+1
  FROM ancestry a JOIN life.drive_sync_nodes p
     ON p.drive_file_id=a.ancestor AND p.connection_key='life-google-drive-primary'
  WHERE a.depth<32 AND p.availability='ACTIVE'
 ), scoped AS (
  SELECT DISTINCT ON(c.fid)
   c.fid,c.revision,c.fname,c.mime,w.workspace_key,c.bytes,c.last_observed_at
  FROM candidates c JOIN ancestry a ON a.fid=c.fid
  JOIN life.workspace_registry w
    ON w.canonical_drive_folder_id=a.ancestor AND w.status='ACTIVE'
  ORDER BY c.fid,a.depth ASC
 )
 SELECT s.fid,s.revision,s.fname,s.mime,s.workspace_key,s.bytes
 FROM scoped s
 LEFT JOIN life.workspace_document_revisions d
   ON d.drive_file_id=s.fid AND d.drive_version=s.revision
 LEFT JOIN life.workspace_document_ingest_failures f
   ON f.drive_file_id=s.fid AND f.drive_version=s.revision
 WHERE d.drive_file_id IS NULL
   AND (f.drive_file_id IS NULL OR (NOT f.quarantine AND f.retry_at<=now()))
 ORDER BY s.last_observed_at DESC,s.fid LIMIT p_limit;
END
$fn$;

-- Register only intentionally provisioned new contexts in approved categories.
-- A direct child with START.md, INDICE.md or Recovery folder is considered an intentional context.
-- All registration is admin-only; the n8n read-only identity gets no writer grant.
CREATE OR REPLACE FUNCTION life.discover_confirmed_workspaces(p_limit integer DEFAULT 100)
RETURNS TABLE(workspace_key text,canonical_drive_folder_id text,canonical_path text)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path TO 'pg_catalog', 'life'
AS $fn$
BEGIN
 IF p_limit < 1 OR p_limit > 200 THEN
   RAISE EXCEPTION 'Invalid workspace discovery limit';
 END IF;
 RETURN QUERY
 WITH approved_parent AS (
  SELECT w.* FROM life.workspace_registry w
  WHERE w.status='ACTIVE'
    AND (w.workspace_key IN (
      'knowledge.courses','knowledge.courses.languages',
      'knowledge.formal_education','knowledge.formal_education.in_progress',
      'knowledge.formal_education.completed','knowledge.formal_education.previous',
      'knowledge.exploration','knowledge.exploration.automation',
      'knowledge.exploration.mkd','knowledge.exploration.systems',
      'ventures.upexflow.hub.projects','ventures.upexflow.products',
      'ventures.upexflow.projects')
      OR w.workspace_key LIKE 'auto_context.%')
 ), eligible AS (
  SELECT parent.workspace_key AS owner_key,parent.canonical_path AS owner_path,
         n.drive_file_id AS folder_id,n.name AS folder_name
  FROM approved_parent parent JOIN life.drive_sync_nodes n
    ON n.connection_key='life-google-drive-primary'
    AND n.drive_parent_id=parent.canonical_drive_folder_id
    AND n.mime_type='application/vnd.google-apps.folder'
    AND n.availability='ACTIVE'
  WHERE n.name !~* '^(old|99[-_]archive|recovery|[0-9][0-9][-_].*|\\.git|node_modules)$'
    AND length(n.name) BETWEEN 1 AND 120
    AND NOT EXISTS (
     SELECT 1 FROM life.workspace_registry existing
     WHERE existing.canonical_drive_folder_id=n.drive_file_id)
    AND EXISTS (
      SELECT 1 FROM life.drive_sync_nodes marker
      WHERE marker.connection_key='life-google-drive-primary'
        AND marker.drive_parent_id=n.drive_file_id
        AND marker.availability='ACTIVE'
        AND (
          (marker.mime_type='application/vnd.google-apps.folder'
            AND marker.name='Recovery')
          OR (marker.name IN ('START.md','INDICE.md')
            AND marker.mime_type='text/markdown')
        )
    )
  ORDER BY n.drive_file_id LIMIT p_limit
 ), inserted AS (
  INSERT INTO life.workspace_registry AS target (workspace_key,logical_key,canonical_drive_folder_id,canonical_path,
     workspace_kind,parent_workspace_key,policy_version,lifecycle_state,status)
  SELECT 'auto_context.'||md5(e.folder_id),
         'auto_context.'||md5(e.folder_id),
         e.folder_id,e.owner_path||'/'||e.folder_name,
         CASE WHEN e.owner_key LIKE 'knowledge.%' THEN 'learning_context'
              ELSE 'venture_context' END,
         e.owner_key,'M5.5-AUTO-DISCOVERY','DISCOVERED','ACTIVE'
  FROM eligible e
  ON CONFLICT DO NOTHING
  RETURNING target.workspace_key,target.canonical_drive_folder_id,target.canonical_path
 )
 SELECT i.workspace_key,i.canonical_drive_folder_id,i.canonical_path
 FROM inserted i;
END
$fn$;
REVOKE ALL ON FUNCTION life.discover_confirmed_workspaces(integer) FROM PUBLIC;
-- No grant to life_n8n_reader or application roles.

-- Fix current-version document ownership after introducing verified more-specific roots.
-- Do NOT change old revisions if their Drive version is no longer current.
WITH RECURSIVE origin AS (
 SELECT r.drive_file_id,r.drive_version,n.drive_parent_id AS ancestor,0 AS depth
 FROM life.workspace_document_revisions r
 JOIN life.drive_sync_nodes n ON n.drive_file_id=r.drive_file_id
 WHERE n.connection_key='life-google-drive-primary'
   AND n.drive_version=r.drive_version AND n.availability='ACTIVE'
 UNION ALL
 SELECT o.drive_file_id,o.drive_version,n.drive_parent_id,o.depth+1
 FROM origin o JOIN life.drive_sync_nodes n ON n.drive_file_id=o.ancestor
 WHERE n.connection_key='life-google-drive-primary'
   AND n.availability='ACTIVE' AND o.depth<32
), best AS (
 SELECT DISTINCT ON(o.drive_file_id,o.drive_version)
   o.drive_file_id,o.drive_version,w.workspace_key
 FROM origin o JOIN life.workspace_registry w
   ON w.canonical_drive_folder_id=o.ancestor AND w.status='ACTIVE'
 ORDER BY o.drive_file_id,o.drive_version,o.depth ASC
)
UPDATE life.workspace_document_revisions r
 SET workspace_key=best.workspace_key
 FROM best
 WHERE r.drive_file_id=best.drive_file_id
 AND r.drive_version=best.drive_version
 AND r.workspace_key<>best.workspace_key;

COMMIT;
