-- INC-019: allow omitted parent metadata without inferring scope.
-- Keep malformed present parents, identity checks and atomic cursor semantics.
-- Known parentless nodes require reconciliation; unknown nodes are not cataloged.
BEGIN;
CREATE OR REPLACE FUNCTION life.apply_drive_change_page_scoped(p_expected_cursor text, p_page jsonb)
RETURNS TABLE(applied_count integer, unavailable_count integer, skipped_outside_scope integer, needs_rescan boolean, next_cursor_saved boolean)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path TO pg_catalog, life
AS $life$
DECLARE
 v_key constant text := 'life-google-drive-primary';
 v_old_cursor text; v_old_status text; v_next text;
 v_changes jsonb; v_event jsonb; v_file jsonb;
 v_id text; v_parent text; v_name text; v_mime text;
 v_known boolean; v_parent_valid boolean; v_removed boolean;
 v_applied integer := 0; v_unavailable integer := 0;
 v_skipped integer := 0; v_rescan boolean := false;
 v_pass integer; v_progress integer; v_retry_id text; v_retry_file jsonb; v_retry_parent text;
 v_observed integer; v_discovered integer; v_changed integer;
BEGIN
 IF p_expected_cursor IS NULL OR length(p_expected_cursor)<1
    OR length(p_expected_cursor)>4096 OR jsonb_typeof(p_page) IS DISTINCT FROM 'object'
 THEN RAISE EXCEPTION 'Invalid Drive change request'; END IF;
 SELECT c.cursor_token,c.status INTO v_old_cursor,v_old_status
 FROM life.drive_sync_connections c
 WHERE c.connection_key=v_key FOR UPDATE;
 IF NOT FOUND OR v_old_status NOT IN ('ACTIVE','NEEDS_RESCAN') THEN
    RAISE EXCEPTION 'Drive baseline not confirmed ACTIVE; cursor unchanged';
 END IF;
 IF v_old_cursor IS DISTINCT FROM p_expected_cursor THEN
    RAISE EXCEPTION 'Drive cursor conflict; refusing stale page';
 END IF;
 v_changes:=p_page->'changes';
 v_next:=COALESCE(NULLIF(p_page->>'nextPageToken',''),NULLIF(p_page->>'newStartPageToken',''));
 IF jsonb_typeof(v_changes) IS DISTINCT FROM 'array'
    OR jsonb_array_length(v_changes)>1000
    OR v_next IS NULL OR length(v_next)>4096 OR v_next~'[\r\n\t]'
 THEN RAISE EXCEPTION 'Incomplete Drive change page; cursor unchanged'; END IF;
 PERFORM pg_advisory_xact_lock(88213336);
 FOR v_event IN SELECT value FROM jsonb_array_elements(v_changes) LOOP
    v_id:=v_event->>'fileId';
    IF coalesce(length(v_id),0)<5 OR length(v_id)>256 THEN
       RAISE EXCEPTION 'Invalid Drive event identity; cursor unchanged';
    END IF;
    v_file:=v_event->'file';
    v_removed:=COALESCE((v_event->>'removed')::boolean,false)
               OR v_file IS NULL OR jsonb_typeof(v_file)='null'
               OR COALESCE((v_file->>'trashed')::boolean,false);
    SELECT EXISTS(SELECT 1 FROM life.drive_sync_nodes n
                  WHERE n.connection_key=v_key AND n.drive_file_id=v_id)
      INTO v_known;
    IF v_removed THEN
       IF NOT v_known THEN v_skipped:=v_skipped+1; CONTINUE; END IF;
       WITH RECURSIVE tree(file_id) AS (
        SELECT n.drive_file_id FROM life.drive_sync_nodes n
          WHERE n.connection_key=v_key AND n.drive_file_id=v_id
        UNION
        SELECT child.drive_file_id FROM life.drive_sync_nodes child
          JOIN tree t ON child.drive_parent_id=t.file_id
          WHERE child.connection_key=v_key
       )
       UPDATE life.drive_sync_nodes n SET availability='UNAVAILABLE',
            last_observed_at=now()
       WHERE n.connection_key=v_key AND n.drive_file_id IN (SELECT file_id FROM tree);
       INSERT INTO life.drive_sync_events(connection_key,drive_file_id,event_kind,after_json)
       VALUES(v_key,v_id,'REMOVED_OR_ACCESS_LOST',v_event);
       v_unavailable:=v_unavailable+1;
       v_rescan:=true;
       CONTINUE;
    END IF;
    IF jsonb_typeof(v_file) IS DISTINCT FROM 'object'
       OR v_file->>'id' IS DISTINCT FROM v_id
       OR (v_file ? 'parents' AND (
           jsonb_typeof(v_file->'parents') IS DISTINCT FROM 'array'
           OR CASE WHEN jsonb_typeof(v_file->'parents')='array'
                   THEN jsonb_array_length(v_file->'parents')>1 ELSE false END))
    THEN RAISE EXCEPTION 'Malformed Drive event metadata; cursor unchanged'; END IF;
    v_parent:=v_file->'parents'->>0;
    -- Drive can omit parents for shared/inaccessible files. Never infer LIFE
    -- ownership. Existing nodes follow the reconciliation path below; unknown
    -- items remain outside the catalog until a scoped full scan verifies them.
    IF v_parent IS NULL THEN v_rescan:=true; END IF;
    v_name:=v_file->>'name';
    v_mime:=v_file->>'mimeType';
    IF v_name IS NULL OR v_mime IS NULL THEN
       RAISE EXCEPTION 'Missing Drive event metadata; cursor unchanged';
    END IF;
    SELECT EXISTS(SELECT 1 FROM life.drive_sync_nodes n
             WHERE n.connection_key=v_key AND n.drive_file_id=v_parent
               AND n.mime_type='application/vnd.google-apps.folder'
               AND n.availability='ACTIVE')
      INTO v_parent_valid;
    IF v_parent_valid THEN
       SELECT observed_count, discovered_count, changed_count
         INTO v_observed,v_discovered,v_changed
       FROM life.observe_drive_children_scoped(v_parent,jsonb_build_array(v_file));
       v_applied:=v_applied+v_observed;
    ELSIF v_known THEN
       WITH RECURSIVE tree(file_id) AS (
        SELECT n.drive_file_id FROM life.drive_sync_nodes n
          WHERE n.connection_key=v_key AND n.drive_file_id=v_id
        UNION
        SELECT child.drive_file_id FROM life.drive_sync_nodes child
          JOIN tree t ON child.drive_parent_id=t.file_id
          WHERE child.connection_key=v_key
       )
       UPDATE life.drive_sync_nodes n SET
          availability='PENDING_RECONCILIATION',
          last_observed_at=now()
       WHERE n.connection_key=v_key AND n.drive_file_id IN (SELECT file_id FROM tree);
       INSERT INTO life.drive_sync_events(connection_key,drive_file_id,event_kind,after_json)
       VALUES(v_key,v_id,'RECONCILIATION',v_event);
       v_rescan:=true;
    ELSE
       -- Account-wide change stream: unrelated files MUST NOT be cataloged.
       -- A new child arriving before its newly-created parent is recovered by
       -- the next full reconciliation, never by guessing ownership.
       v_skipped:=v_skipped+1;
    END IF;
 END LOOP;
 -- Drive may return a child before its newly created parent in one page.
 -- Reconsider unrecognized entries after known folders have been ingested.
 FOR v_pass IN 1..20 LOOP
   v_progress:=0;
   FOR v_event IN SELECT value FROM jsonb_array_elements(v_changes) LOOP
     IF coalesce((v_event->>'removed')::boolean,false)
       OR coalesce((v_event->'file'->>'trashed')::boolean,false)
     THEN CONTINUE; END IF;
     v_retry_id:=v_event->>'fileId';
     v_retry_file:=v_event->'file';
     IF v_retry_file IS NULL OR jsonb_typeof(v_retry_file)<>'object' THEN CONTINUE; END IF;
     IF EXISTS(SELECT 1 FROM life.drive_sync_nodes n
               WHERE n.connection_key=v_key AND n.drive_file_id=v_retry_id) THEN
       CONTINUE;
     END IF;
     v_retry_parent:=v_retry_file->'parents'->>0;
     IF EXISTS (SELECT 1 FROM life.drive_sync_nodes n WHERE n.connection_key=v_key
                AND n.drive_file_id=v_retry_parent
                AND n.mime_type='application/vnd.google-apps.folder'
                AND n.availability='ACTIVE') THEN
       SELECT observed_count,discovered_count,changed_count
         INTO v_observed,v_discovered,v_changed
       FROM life.observe_drive_children_scoped(v_retry_parent,jsonb_build_array(v_retry_file));
       v_applied:=v_applied+v_observed;
       v_skipped:=greatest(v_skipped-1,0);
       v_progress:=v_progress+1;
     END IF;
   END LOOP;
   EXIT WHEN v_progress=0;
 END LOOP;
 IF EXISTS (
   SELECT 1 FROM jsonb_array_elements(v_changes) AS e(item)
   WHERE e.item->'file'->'parents'->>0 IN (
       SELECT x.item->>'fileId'
       FROM jsonb_array_elements(v_changes) AS x(item)
   )
     AND NOT EXISTS (
       SELECT 1 FROM life.drive_sync_nodes n
       WHERE n.connection_key=v_key AND n.drive_file_id=e.item->>'fileId'
     )
 ) THEN
   -- A same-page ancestry ambiguity must be revisited by a full scan.
   v_rescan:=true;
 END IF;
 UPDATE life.drive_sync_connections c SET cursor_token=v_next,
   status=CASE WHEN v_rescan THEN 'NEEDS_RESCAN' ELSE c.status END,
   last_poll_at=now(),updated_at=now()
 WHERE c.connection_key=v_key AND c.cursor_token=p_expected_cursor;
 IF NOT FOUND THEN RAISE EXCEPTION 'Cursor did not advance atomically'; END IF;
 RETURN QUERY SELECT v_applied,v_unavailable,v_skipped,v_rescan,true;
END
$life$;
REVOKE ALL ON FUNCTION life.apply_drive_change_page_scoped(text,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.apply_drive_change_page_scoped(text,jsonb) TO life_n8n_reader;
COMMIT;
