-- LIFE M5.4: atomic n8n Data Table inbox dispatch; no schema changes.
-- Existing rows 1..46 are an immutable pre-cutover baseline.
BEGIN;
CREATE OR REPLACE FUNCTION life.dispatch_mcp_inbox_v2(p_rows jsonb,p_worker text)
RETURNS TABLE(id bigint,request_id text,operacao text,term text,workspace_key text,created_by text,agent_context text,claim_token uuid,queue_id bigint)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,life AS $$
DECLARE v_row jsonb;v_id bigint;v_request text;v_operation text;v_workspace text;v_by text;v_context text;v_term text;
        v_key text;v_identity uuid;v_payload jsonb;
BEGIN
 IF session_user <> 'life_n8n_reader' THEN
   RAISE EXCEPTION 'Only n8n reader principal may dispatch shared inbox' USING ERRCODE='42501';
 END IF;
 IF coalesce(p_worker,'') !~ '^[0-9]{1,20}$' OR jsonb_typeof(p_rows) <> 'array'
    OR jsonb_array_length(p_rows)>5000 THEN RAISE EXCEPTION 'Invalid worker or inbox batch'; END IF;
 FOR v_row IN SELECT value FROM jsonb_array_elements(p_rows) LOOP
   IF jsonb_typeof(v_row)<>'object' OR coalesce(v_row->>'id','') !~ '^[0-9]{1,12}$' THEN CONTINUE; END IF;
   v_id := (v_row->>'id')::bigint;
   IF v_id<=46 THEN CONTINUE; END IF;
   v_request := coalesce(v_row->>'request_id','');
   v_operation := coalesce(v_row->>'operacao','');
   v_workspace := coalesce(nullif(v_row->>'workspace_key',''),'core.registry');
   v_by := left(coalesce(v_row->>'created_by','unknown'),160);
   v_context := left(coalesce(v_row->>'agent_context','{}'),2000);
   v_term := left(coalesce(v_row->>'term',''),300);
   IF v_request !~ '^[A-Za-z0-9._:-]{8,150}$'
      OR v_operation NOT IN ('launchpad','recovery','artefatos','continuidade','fila_recovery','help','startfull','curso','drive','inventario','cursor','changes')
      OR length(v_workspace)>100 THEN CONTINUE; END IF;
   IF NOT EXISTS(SELECT 1 FROM life.workspace_registry w WHERE w.workspace_key=v_workspace) THEN CONTINUE; END IF;
   -- Identity is DECLARED and DISABLED. This does not grant any authorization.
   v_key := 'declared/inbox/' || left(regexp_replace(lower(v_by),'[^a-z0-9._-]','_','g'),80);
   INSERT INTO life.agent_identities_v2(identity_key,provider,surface,trust_level,is_enabled)
   VALUES(v_key,'unknown','unknown','DECLARED',false)
   ON CONFLICT(identity_key) DO NOTHING;
   SELECT a.identity_id INTO v_identity FROM life.agent_identities_v2 a WHERE a.identity_key=v_key;
   v_payload := jsonb_build_object('transport','n8n_data_table','inbox_row_id',v_id,
                 'term',v_term,'agent_context',v_context);
   INSERT INTO life.agent_requests_v2(request_id,identity_id,declared_by,operation,workspace_key,request_payload)
   VALUES(v_request,v_identity,v_by,v_operation,v_workspace,v_payload)
   ON CONFLICT ON CONSTRAINT agent_requests_v2_request_id_key DO NOTHING;
 END LOOP;
 RETURN QUERY
 WITH picked AS (
   SELECT r.queue_id FROM life.agent_requests_v2 r
   WHERE (r.status='QUEUED' OR (r.status='CLAIMED' AND r.claim_until < clock_timestamp() AND r.operation IN ('launchpad','continuidade','fila_recovery','help','recovery','artefatos'))) AND r.attempts < 5 AND r.request_payload->>'transport'='n8n_data_table'
   ORDER BY r.queue_id FOR UPDATE SKIP LOCKED LIMIT 1
 ), updated AS (
   UPDATE life.agent_requests_v2 r
   SET status='CLAIMED',claimed_at=clock_timestamp(),claim_until=clock_timestamp()+interval '1 hour',
       claimed_actor=p_worker,claim_token=gen_random_uuid(),attempts=attempts+1
   FROM picked WHERE r.queue_id=picked.queue_id RETURNING r.*
 )
 SELECT (u.request_payload->>'inbox_row_id')::bigint,u.request_id,u.operation,
        coalesce(u.request_payload->>'term',''),u.workspace_key,u.declared_by,
        coalesce(u.request_payload->>'agent_context','{}'),u.claim_token,u.queue_id
 FROM updated u;
END $$;
REVOKE ALL ON FUNCTION life.dispatch_mcp_inbox_v2(jsonb,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.dispatch_mcp_inbox_v2(jsonb,text) TO life_n8n_reader;

CREATE OR REPLACE FUNCTION life.complete_mcp_inbox_v2(p_request_id text,p_claim_token uuid,p_items jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,life AS $$
DECLARE v_result jsonb;v_count integer;
BEGIN
 IF session_user <> 'life_n8n_reader' THEN
   RAISE EXCEPTION 'Only n8n reader principal may complete shared inbox' USING ERRCODE='42501';
 END IF;
 IF jsonb_typeof(p_items)<>'array' OR jsonb_array_length(p_items)>1000 THEN
   RAISE EXCEPTION 'Invalid response items'; END IF;
 UPDATE life.agent_requests_v2
 SET status='DONE',response=jsonb_build_object('items',p_items),
     finished_at=clock_timestamp(),claim_until=NULL
 WHERE request_id=p_request_id AND claim_token=p_claim_token
   AND status='CLAIMED' AND claim_until>=clock_timestamp()
   AND request_payload->>'transport'='n8n_data_table'
 RETURNING response INTO v_result;
 IF v_result IS NULL THEN
   SELECT response INTO v_result FROM life.agent_requests_v2
   WHERE request_id=p_request_id AND claim_token=p_claim_token AND status='DONE'
     AND request_payload->>'transport'='n8n_data_table';
 END IF;
 RETURN jsonb_build_object('success',v_result IS NOT NULL,'items',coalesce(v_result->'items','[]'::jsonb),'request_id',p_request_id);
END $$;
REVOKE ALL ON FUNCTION life.complete_mcp_inbox_v2(text,uuid,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.complete_mcp_inbox_v2(text,uuid,jsonb) TO life_n8n_reader;
COMMIT;

