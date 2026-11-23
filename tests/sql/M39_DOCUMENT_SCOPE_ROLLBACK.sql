\set ON_ERROR_STOP on
BEGIN;
DO $test$
DECLARE v_file_id text; v_workspace text; v_total int;
BEGIN
 IF NOT EXISTS(SELECT 1 FROM life.workspace_registry
               WHERE workspace_key='knowledge.exploration.automation.automatiklabs') THEN
  RAISE EXCEPTION 'Canonical workspace missing';
 END IF;
 INSERT INTO life.drive_sync_nodes(
    connection_key,drive_file_id,drive_parent_id,name,mime_type,
    drive_version,file_size,availability,last_observed_at)
 VALUES('life-google-drive-primary','M39-TEST-NESTED-DOCX-20261123',
    '1MoBu2f5jpVbbh2ZDtFXBHRQrkY3e4Fa1','m39-test.docx',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '1',123,'ACTIVE',now());
 v_file_id:='M39-TEST-NESTED-DOCX-20261123';
 SELECT p.workspace_key INTO v_workspace
 FROM life.pending_workspace_documents(100) p WHERE p.drive_file_id=v_file_id;
 IF v_workspace IS DISTINCT FROM 'knowledge.exploration.automation.automatiklabs'
 THEN RAISE EXCEPTION 'Wrong nested workspace attribution: %',v_workspace; END IF;
 INSERT INTO life.workspace_document_revisions(
  drive_file_id,drive_version,workspace_key,source_name,source_mime,
  source_bytes,source_sha256,extracted_sha256,segment_count)
 SELECT n.drive_file_id,n.drive_version,
        'knowledge.exploration.automation.automatiklabs',n.name,n.mime_type,
        greatest(n.file_size,1),repeat('a',64),repeat('b',64),1
 FROM life.drive_sync_nodes n WHERE n.drive_file_id=v_file_id;
 INSERT INTO life.workspace_document_segments(
  drive_file_id,drive_version,ordinal,segment_sha256,content)
 SELECT n.drive_file_id,n.drive_version,1,repeat('c',64),'Test only content'
 FROM life.drive_sync_nodes n WHERE n.drive_file_id=v_file_id;
 SELECT count(*) INTO v_total FROM life.pending_workspace_documents(100)
 WHERE drive_file_id=v_file_id;
 IF v_total<>0 THEN RAISE EXCEPTION 'Index did not suppress duplicate'; END IF;
 RAISE NOTICE 'M39_SQL_OK scope, indexing, idempotent candidate exclusion';
END
$test$;
ROLLBACK;