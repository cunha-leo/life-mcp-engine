\set ON_ERROR_STOP on
BEGIN;
DO $test$
DECLARE v_run uuid; v_old uuid; v_stage smallint; v_count int;
        v_sha text := repeat('a',64);
BEGIN
 INSERT INTO life.workspace_start_full_runs(workspace_key,adapter_id,execution_id,
         protocol_version,scope_fingerprint,progress_folder_id)
 VALUES('core.registry','test-adapter','test-run-m33-001',
         'v1.6','verified-sources-test','test-progress-folder-001') RETURNING run_id INTO v_run;

 BEGIN
  PERFORM life.record_start_full_receipt(v_run,2::smallint,'test-file-22222222',
             v_sha,'verified-sources-test','["drive:source"]'::jsonb);
  RAISE EXCEPTION 'Skipped stage accepted';
 EXCEPTION WHEN OTHERS THEN
  IF SQLERRM NOT LIKE 'Cannot skip%' THEN RAISE; END IF;
 END;

 SELECT life.record_start_full_receipt(v_run,1::smallint,'test-file-11111111',
            v_sha,'verified-sources-test','["drive:source"]'::jsonb) INTO v_stage;
 IF v_stage<>1 THEN RAISE EXCEPTION 'E1 not persisted'; END IF;
 PERFORM life.record_start_full_receipt(v_run,1::smallint,'test-file-11111111',
            v_sha,'verified-sources-test','["drive:source"]'::jsonb);
 SELECT count(*) INTO v_count FROM life.workspace_start_full_receipts WHERE run_id=v_run;
 IF v_count<>1 THEN RAISE EXCEPTION 'Replay duplicated receipt'; END IF;

 BEGIN
  PERFORM life.record_start_full_receipt(v_run,1::smallint,'test-file-conflict',
      v_sha,'verified-sources-test','["drive:other"]'::jsonb);
  RAISE EXCEPTION 'Immutable conflict accepted';
 EXCEPTION WHEN OTHERS THEN
  IF SQLERRM NOT LIKE 'Immutable%' THEN RAISE; END IF;
 END;
 BEGIN
  PERFORM life.record_start_full_receipt(v_run,2::smallint,'test-file-22222222',
       v_sha,'changed-sources','["drive:source"]'::jsonb);
  RAISE EXCEPTION 'Changed fingerprint accepted';
 EXCEPTION WHEN OTHERS THEN
  IF SQLERRM NOT LIKE 'Start-Full fingerprint%' THEN RAISE; END IF;
 END;

 FOR i IN 2..12 LOOP
  PERFORM life.record_start_full_receipt(v_run,i::smallint,
      'test-checkpoint-E'||i||'-0001',v_sha,'verified-sources-test',
      '["drive:source"]'::jsonb);
 END LOOP;
 IF (SELECT state FROM life.workspace_start_full_runs WHERE run_id=v_run)<>'COMPLETED'
    OR (SELECT count(*) FROM life.workspace_start_full_receipts WHERE run_id=v_run)<>12
 THEN RAISE EXCEPTION 'E12 did not complete'; END IF;

 INSERT INTO life.workspace_start_full_runs(workspace_key,adapter_id,execution_id,
         protocol_version,scope_fingerprint,progress_folder_id)
 VALUES('core.registry','test-adapter','test-run-v15-002',
         'v1.5','verified-sources-test','test-progress-folder-002') RETURNING run_id INTO v_old;
 BEGIN
  PERFORM life.record_start_full_receipt(v_old,12::smallint,'test-invalid-E12-000',
      v_sha,'verified-sources-test','["drive:source"]'::jsonb);
  RAISE EXCEPTION 'v1.5 E12 accepted';
 EXCEPTION WHEN OTHERS THEN
  IF SQLERRM NOT LIKE 'Stage outside%' THEN RAISE; END IF;
 END;

 INSERT INTO life.workspace_activity_journal(
    workspace_key,adapter_id,execution_id,category,epistemic_state,
    summary,evidence_refs,idempotency_key)
 VALUES('core.registry','test-adapter','test-run-m33-001','note','verified',
        'Stage receipt test completed','["drive:source"]'::jsonb,
        'M33-CONTINUITY-SQL-TEST-EVENT-001');

 INSERT INTO life.workspace_context_handoffs(
    workspace_key,version,adapter_id,execution_id,checkpoint_digest,summary,
    next_action,event_ids,idempotency_key)
 VALUES('core.registry',1,'test-adapter','test-run-m33-001',v_sha,
        'Verified test checkpoint','Continue from E12',
        '["M33-CONTINUITY-SQL-TEST-EVENT-001"]'::jsonb,
        'M33-TEST-HANDOFF-001');
 INSERT INTO life.workspace_knowledge_links(
    from_workspace_key,to_workspace_key,source_ref,relation_kind,
    epistemic_state,evidence_refs,idempotency_key)
 VALUES('core.registry','knowledge.exploration.automation',
        'drive:source','references','hypothesis',
        '["drive:source"]'::jsonb,'M33-CONTINUITY-SQL-TEST-LINK-001');
 RAISE NOTICE 'M33_SQL_ACCEPTANCE_OK: E1-E12 order, immutable replay, scoped evidence, v1.5 guard, journal, handoff, links';
END $test$;
ROLLBACK;