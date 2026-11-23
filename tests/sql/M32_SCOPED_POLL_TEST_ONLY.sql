\set ON_ERROR_STOP on
BEGIN;
UPDATE life.drive_sync_connections
 SET status='ACTIVE' WHERE connection_key='life-google-drive-primary';
DO $test$
DECLARE
 v_tok text; v_after text; v_cnt bigint; v_applied int; v_outside int;
 v_root constant text := '1nP_wcNgtjLYheJJ_6S63b5r-frwWEW69';
BEGIN
 SELECT cursor_token INTO v_tok FROM life.drive_sync_connections
   WHERE connection_key='life-google-drive-primary';
 IF v_tok IS NULL THEN RAISE EXCEPTION 'No initial cursor'; END IF;
 SELECT applied_count,skipped_outside_scope INTO v_applied,v_outside
 FROM life.apply_drive_change_page_scoped(v_tok,jsonb_build_object(
  'newStartPageToken',v_tok||'-test-1',
  'changes',jsonb_build_array(jsonb_build_object(
   'fileId','LIFE_TEST_SCOPED_20261123',
   'file',jsonb_build_object(
      'id','LIFE_TEST_SCOPED_20261123',
      'name','test-only.md','mimeType','text/markdown',
      'parents',jsonb_build_array(v_root),'version','1',
      'modifiedTime','2026-11-23T19:40:00Z','trashed',false)))));
 IF v_applied<>1 OR v_outside<>0 THEN RAISE EXCEPTION 'Scoped creation failed'; END IF;
 SELECT cursor_token INTO v_after FROM life.drive_sync_connections
   WHERE connection_key='life-google-drive-primary';
 IF v_after<>v_tok||'-test-1' THEN RAISE EXCEPTION 'Cursor not advanced'; END IF;
 SELECT count(*) INTO v_cnt FROM life.drive_sync_nodes
  WHERE connection_key='life-google-drive-primary' AND drive_file_id='LIFE_TEST_SCOPED_20261123';
 IF v_cnt<>1 THEN RAISE EXCEPTION 'File not persisted'; END IF;
 -- Account-wide unrelated changes must never become LIFE records.
 SELECT applied_count,skipped_outside_scope INTO v_applied,v_outside
 FROM life.apply_drive_change_page_scoped(v_after,jsonb_build_object(
  'newStartPageToken',v_tok||'-test-2',
  'changes',jsonb_build_array(jsonb_build_object(
   'fileId','LIFE_TEST_OUTSIDE_20261123',
   'file',jsonb_build_object(
      'id','LIFE_TEST_OUTSIDE_20261123',
      'name','outside.md','mimeType','text/markdown',
      'parents',jsonb_build_array('some-unknown-root-123'),
      'version','1','modifiedTime','2026-11-23T19:40:00Z','trashed',false)))));
 IF v_applied<>0 OR v_outside<>1 THEN RAISE EXCEPTION 'Outside-scope change accepted'; END IF;
 SELECT count(*) INTO v_cnt FROM life.drive_sync_nodes
  WHERE drive_file_id='LIFE_TEST_OUTSIDE_20261123';
 IF v_cnt<>0 THEN RAISE EXCEPTION 'Outside-scope item persisted'; END IF;
 -- Changes may be delivered with a new child before its new folder.
 SELECT applied_count,skipped_outside_scope INTO v_applied,v_outside
 FROM life.apply_drive_change_page_scoped(v_tok||'-test-2',jsonb_build_object(
  'newStartPageToken',v_tok||'-test-3',
  'changes',jsonb_build_array(
   jsonb_build_object('fileId','LIFE_TEST_NESTED_CHILD_20261123',
     'file',jsonb_build_object('id','LIFE_TEST_NESTED_CHILD_20261123',
       'name','child.md','mimeType','text/markdown',
       'parents',jsonb_build_array('LIFE_TEST_NESTED_FOLDER_20261123'),
       'version','1','modifiedTime','2026-11-23T19:40:00Z','trashed',false)),
   jsonb_build_object('fileId','LIFE_TEST_NESTED_FOLDER_20261123',
     'file',jsonb_build_object('id','LIFE_TEST_NESTED_FOLDER_20261123',
       'name','Folder','mimeType','application/vnd.google-apps.folder',
       'parents',jsonb_build_array(v_root),
       'version','1','modifiedTime','2026-11-23T19:40:00Z','trashed',false)))));
 IF v_applied<>2 OR v_outside<>0 THEN
   RAISE EXCEPTION 'Reordered same-page ancestry was lost';
 END IF;
 -- The same page cannot be replayed with stale cursor.
 BEGIN
  PERFORM * FROM life.apply_drive_change_page_scoped(v_tok,jsonb_build_object(
    'newStartPageToken','should-never-save','changes','[]'::jsonb));
  RAISE EXCEPTION 'Stale cursor accepted';
 EXCEPTION WHEN OTHERS THEN
  IF SQLERRM NOT LIKE 'Drive cursor conflict%' THEN
     RAISE EXCEPTION 'Unexpected stale-cursor error: %',SQLERRM;
  END IF;
 END;
 RAISE NOTICE 'M32_TESTS_OK: scoped insert, out-of-scope ignore, atomic cursor and stale replay';
END
$test$;
ROLLBACK;
