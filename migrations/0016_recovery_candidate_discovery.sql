-- M3.7: detect versioned R package candidates in the existing Drive metadata
-- mirror. Metadata discovery is NOT checksum verification, SQL import or R release.
BEGIN;

CREATE TABLE IF NOT EXISTS life.recovery_ingest_candidates (
 candidate_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 drive_file_id text NOT NULL,
 drive_version text NOT NULL,
 file_name text NOT NULL,
 version_number integer NOT NULL CHECK(version_number>=10),
 drive_parent_id text NOT NULL,
 file_size bigint,
 content_md5 text,
 status text NOT NULL CHECK(status IN
    ('DISCOVERED','ALREADY_CATALOGED','VERIFYING','VERIFIED','INGESTING',
     'VALIDATED','RETRY','QUARANTINED')),
 catalog_recovery_key text,
 first_observed_at timestamptz NOT NULL DEFAULT now(),
 last_observed_at timestamptz NOT NULL DEFAULT now(),
 last_error_code text,
 UNIQUE(drive_file_id,drive_version)
);
CREATE INDEX IF NOT EXISTS recovery_candidates_pending
 ON life.recovery_ingest_candidates(status,version_number,first_observed_at);

CREATE OR REPLACE FUNCTION life.queue_versioned_recovery_from_drive()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER
SET search_path TO pg_catalog,life AS $life$
DECLARE v_number int; v_current text; v_status text;
BEGIN
 IF NEW.connection_key IS DISTINCT FROM 'life-google-drive-primary'
    OR NEW.drive_parent_id IS DISTINCT FROM '1KlNj8yn8l3nymlkivxAnhqshBZQJi0-N'
    OR NEW.mime_type IS DISTINCT FROM 'application/zip'
    OR NEW.availability IS DISTINCT FROM 'ACTIVE'
    OR NEW.name !~ '^LIFE-MCP-MVP-BLUEPRINT-R[0-9]+-[0-9]{4}-[0-9]{2}-[0-9]{2}[.]zip$'
 THEN RETURN NEW; END IF;
 v_number:=substring(NEW.name FROM '-R([0-9]+)-')::integer;
 IF v_number < 10 THEN RETURN NEW; END IF;
 SELECT r.recovery_key INTO v_current
 FROM life.recovery_packages r
 WHERE r.recovery_key LIKE ('R'||v_number::text||':%')
 ORDER BY r.created_at DESC LIMIT 1;
 v_status:=CASE WHEN v_current IS NULL THEN 'DISCOVERED'
                ELSE 'ALREADY_CATALOGED' END;
 INSERT INTO life.recovery_ingest_candidates(
  drive_file_id,drive_version,file_name,version_number,drive_parent_id,
  file_size,content_md5,status,catalog_recovery_key)
 VALUES(NEW.drive_file_id,COALESCE(NEW.drive_version,'unknown'),
        NEW.name,v_number,NEW.drive_parent_id,
        NEW.file_size,NEW.content_md5,v_status,v_current)
 ON CONFLICT(drive_file_id,drive_version)
 DO UPDATE SET last_observed_at=now()
 WHERE life.recovery_ingest_candidates.file_name=EXCLUDED.file_name
   AND life.recovery_ingest_candidates.drive_parent_id=EXCLUDED.drive_parent_id;
 RETURN NEW;
END $life$;

DROP TRIGGER IF EXISTS trg_life_discover_recovery_zip ON life.drive_sync_nodes;
CREATE TRIGGER trg_life_discover_recovery_zip
 AFTER INSERT OR UPDATE OF name,drive_parent_id,mime_type,drive_version,availability
 ON life.drive_sync_nodes
 FOR EACH ROW EXECUTE FUNCTION life.queue_versioned_recovery_from_drive();

-- Backfill only the metadata currently observed inside the canonical Recovery.
-- Never change historical candidates to completed merely from an R-like name.
UPDATE life.drive_sync_nodes d
SET drive_version=d.drive_version
WHERE d.connection_key='life-google-drive-primary'
  AND d.drive_parent_id='1KlNj8yn8l3nymlkivxAnhqshBZQJi0-N'
  AND d.mime_type='application/zip'
  AND d.availability='ACTIVE'
  AND d.name ~ '^LIFE-MCP-MVP-BLUEPRINT-R[0-9]+-[0-9]{4}-[0-9]{2}-[0-9]{2}[.]zip$';

REVOKE ALL ON life.recovery_ingest_candidates FROM PUBLIC;
REVOKE ALL ON FUNCTION life.queue_versioned_recovery_from_drive() FROM PUBLIC;

CREATE OR REPLACE FUNCTION life.list_recovery_candidates_scoped()
RETURNS TABLE(version_number integer,file_name text,drive_file_id text,
 drive_version text,status text,first_observed_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $life$
 SELECT c.version_number,c.file_name,c.drive_file_id,c.drive_version,
        c.status,c.first_observed_at
 FROM life.recovery_ingest_candidates c
 WHERE c.version_number>=10
 ORDER BY c.version_number DESC,c.first_observed_at DESC LIMIT 50
$life$;
REVOKE ALL ON FUNCTION life.list_recovery_candidates_scoped() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.list_recovery_candidates_scoped() TO life_n8n_reader;
COMMIT;