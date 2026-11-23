\set ON_ERROR_STOP on
BEGIN;
DO $test$
DECLARE v_n int; v_status text;
BEGIN
 SELECT count(*) INTO v_n FROM life.recovery_ingest_candidates
 WHERE status='ALREADY_CATALOGED' AND version_number BETWEEN 10 AND 15;
 IF v_n<>6 THEN RAISE EXCEPTION 'Backfill expected 6 R10-R15, got %',v_n; END IF;
 INSERT INTO life.drive_sync_nodes(
   connection_key,drive_file_id,drive_parent_id,name,mime_type,drive_version,
   file_size,availability)
 VALUES('life-google-drive-primary','LIFE-M37-TEST-R16-NEW',
  '1KlNj8yn8l3nymlkivxAnhqshBZQJi0-N',
  'LIFE-MCP-MVP-BLUEPRINT-R16-2026-11-24.zip',
  'application/zip','1',8192,'ACTIVE');
 SELECT status INTO v_status FROM life.recovery_ingest_candidates
 WHERE drive_file_id='LIFE-M37-TEST-R16-NEW';
 IF v_status<>'DISCOVERED' THEN
    RAISE EXCEPTION 'New R16 should be DISCOVERED, got %',v_status;
 END IF;
 INSERT INTO life.drive_sync_nodes(
   connection_key,drive_file_id,drive_parent_id,name,mime_type,drive_version,
   file_size,availability)
 VALUES('life-google-drive-primary','LIFE-M37-TEST-OUTSIDE-NEW',
  '1RDnn3bkLypfhzwDUI8ieqVQ927WdQouY',
  'LIFE-MCP-MVP-BLUEPRINT-R17-2026-11-24.zip',
  'application/zip','1',9000,'ACTIVE');
 IF EXISTS(SELECT 1 FROM life.recovery_ingest_candidates
           WHERE drive_file_id='LIFE-M37-TEST-OUTSIDE-NEW') THEN
   RAISE EXCEPTION 'Out-of-scope R17 was queued';
 END IF;
 UPDATE life.drive_sync_nodes SET drive_version='1'
 WHERE drive_file_id='LIFE-M37-TEST-R16-NEW'
 AND connection_key='life-google-drive-primary';
 IF (SELECT count(*) FROM life.recovery_ingest_candidates
     WHERE drive_file_id='LIFE-M37-TEST-R16-NEW')<>1 THEN
  RAISE EXCEPTION 'Duplicate discovery job';
 END IF;
 RAISE NOTICE 'M37_TESTS_OK: existing packages, R16 discovery, outside scope, idempotence';
END
$test$;
SET ROLE life_n8n_reader;
SELECT version_number,status FROM life.list_recovery_candidates_scoped()
WHERE version_number=15;
RESET ROLE;
ROLLBACK;