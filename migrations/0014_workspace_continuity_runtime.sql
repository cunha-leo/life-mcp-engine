-- LIFE M3.3: workspace-scoped continuity, append-only provenance and E-stage receipts.
-- Registry ownership is preserved; no automatic initialization of UNKNOWN workspaces.
-- Invoker rights: no SECURITY DEFINER write bypass.
BEGIN;

CREATE TABLE IF NOT EXISTS life.workspace_start_full_runs (
  run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
  adapter_id text NOT NULL CHECK (length(adapter_id) BETWEEN 1 AND 128),
  execution_id text NOT NULL CHECK (length(execution_id) BETWEEN 1 AND 256),
  protocol_version text NOT NULL CHECK (protocol_version IN ('v1.5','v1.6')),
  scope_fingerprint text NOT NULL CHECK (length(scope_fingerprint) BETWEEN 8 AND 256),
  progress_folder_id text NOT NULL CHECK (length(progress_folder_id) BETWEEN 8 AND 256),
  state text NOT NULL DEFAULT 'IN_PROGRESS'
    CHECK(state IN ('IN_PROGRESS','INTERRUPTED','COMPLETED','STALE','BLOCKED')),
  started_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(adapter_id,execution_id),
  UNIQUE(adapter_id,progress_folder_id),
  UNIQUE(run_id,workspace_key)
);
CREATE INDEX IF NOT EXISTS idx_life_sf_workspace
ON life.workspace_start_full_runs(workspace_key,started_at DESC);

CREATE TABLE IF NOT EXISTS life.workspace_start_full_receipts (
  run_id uuid NOT NULL REFERENCES life.workspace_start_full_runs(run_id),
  stage_number smallint NOT NULL CHECK(stage_number BETWEEN 1 AND 12),
  checkpoint_file_id text NOT NULL CHECK(length(checkpoint_file_id) >= 8),
  checkpoint_sha256 char(64) NOT NULL CHECK(checkpoint_sha256 ~ '^[0-9a-f]{64}$'),
  source_fingerprint text NOT NULL,
  source_refs jsonb NOT NULL CHECK(jsonb_typeof(source_refs)='array'
                                   AND jsonb_array_length(source_refs)>0),
  verified_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(run_id,stage_number),
  UNIQUE(checkpoint_file_id)
);

CREATE TABLE IF NOT EXISTS life.workspace_activity_journal (
  event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
  adapter_id text NOT NULL,
  execution_id text NOT NULL,
  session_ref text,
  category text NOT NULL CHECK(category IN ('lesson','note','decision','hypothesis',
      'question','artifact','checkpoint','handoff','incident','correction')),
  epistemic_state text NOT NULL CHECK(epistemic_state IN
     ('source','hypothesis','approved','implemented','verified')),
  summary text NOT NULL CHECK(length(summary) BETWEEN 1 AND 10000),
  evidence_refs jsonb NOT NULL CHECK(jsonb_typeof(evidence_refs)='array'),
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb CHECK(jsonb_typeof(metadata)='object'),
  idempotency_key text NOT NULL UNIQUE CHECK(length(idempotency_key) BETWEEN 8 AND 256),
  recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_life_journal_workspace
ON life.workspace_activity_journal(workspace_key,recorded_at DESC);

CREATE TABLE IF NOT EXISTS life.workspace_context_handoffs (
  checkpoint_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
  version bigint NOT NULL CHECK(version >= 1),
  adapter_id text NOT NULL,
  execution_id text NOT NULL,
  previous_digest char(64),
  checkpoint_digest char(64) NOT NULL CHECK(checkpoint_digest ~ '^[0-9a-f]{64}$'),
  summary text NOT NULL CHECK(length(summary) BETWEEN 1 AND 10000),
  next_action text NOT NULL CHECK(length(next_action) BETWEEN 1 AND 5000),
  event_ids jsonb NOT NULL CHECK(jsonb_typeof(event_ids)='array'
                         AND jsonb_array_length(event_ids)>0),
  idempotency_key text NOT NULL UNIQUE CHECK(length(idempotency_key) BETWEEN 8 AND 256),
  external_file_id text,
  external_status text NOT NULL DEFAULT 'DB_ONLY' CHECK(external_status IN ('DB_ONLY','EXTERNAL_VERIFIED')),
  recorded_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(workspace_key,version),
  UNIQUE(workspace_key,checkpoint_digest)
);
CREATE INDEX IF NOT EXISTS idx_life_handoff_workspace
ON life.workspace_context_handoffs(workspace_key,version DESC);

CREATE TABLE IF NOT EXISTS life.workspace_knowledge_links (
  link_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  from_workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
  to_workspace_key text NOT NULL REFERENCES life.workspace_registry(workspace_key),
  source_ref text NOT NULL,
  relation_kind text NOT NULL CHECK(relation_kind IN
    ('references','inspired_by','supports','contradicts','derived_from')),
  epistemic_state text NOT NULL CHECK(epistemic_state IN
     ('source','hypothesis','approved','implemented','verified')),
  evidence_refs jsonb NOT NULL CHECK(jsonb_typeof(evidence_refs)='array'
                               AND jsonb_array_length(evidence_refs)>0),
  idempotency_key text NOT NULL UNIQUE,
  recorded_at timestamptz NOT NULL DEFAULT now()
);

-- Contract: a stage may only advance sequentially and for a matching
-- fingerprint. Never infer progression from a folder name or timestamps.
CREATE OR REPLACE FUNCTION life.record_start_full_receipt(
  p_run_id uuid,p_stage smallint,p_checkpoint_file_id text,
  p_checkpoint_sha256 text,p_source_fingerprint text,p_source_refs jsonb)
RETURNS smallint LANGUAGE plpgsql SECURITY INVOKER
SET search_path TO pg_catalog,life AS $life$
DECLARE v_run life.workspace_start_full_runs%ROWTYPE;
        v_prior life.workspace_start_full_receipts%ROWTYPE;
        v_count int; v_limit int;
BEGIN
  SELECT * INTO v_run FROM life.workspace_start_full_runs
  WHERE run_id=p_run_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Unknown Start-Full run'; END IF;
  IF v_run.state NOT IN ('IN_PROGRESS','INTERRUPTED') THEN
    RAISE EXCEPTION 'Start-Full run is not writable'; END IF;
  IF p_source_fingerprint IS DISTINCT FROM v_run.scope_fingerprint THEN
    RAISE EXCEPTION 'Start-Full fingerprint changed; reconcile first'; END IF;
  IF p_checkpoint_sha256 !~ '^[0-9a-f]{64}$'
     OR jsonb_typeof(p_source_refs) IS DISTINCT FROM 'array'
     OR jsonb_array_length(p_source_refs)=0 THEN
    RAISE EXCEPTION 'Verified checkpoint evidence required'; END IF;
  v_limit:=CASE v_run.protocol_version WHEN 'v1.5' THEN 11 ELSE 12 END;
  IF p_stage<1 OR p_stage>v_limit THEN RAISE EXCEPTION 'Stage outside protocol'; END IF;
  SELECT count(*) INTO v_count FROM life.workspace_start_full_receipts
    WHERE run_id=p_run_id;
  IF p_stage<=v_count THEN
    SELECT * INTO v_prior FROM life.workspace_start_full_receipts
      WHERE run_id=p_run_id AND stage_number=p_stage;
    IF v_prior.checkpoint_file_id IS DISTINCT FROM p_checkpoint_file_id
      OR v_prior.checkpoint_sha256 IS DISTINCT FROM p_checkpoint_sha256::char(64)
      OR v_prior.source_refs IS DISTINCT FROM p_source_refs THEN
      RAISE EXCEPTION 'Immutable Start-Full receipt conflict'; END IF;
    RETURN v_count::smallint;
  END IF;
  IF p_stage<>v_count+1 THEN RAISE EXCEPTION 'Cannot skip a Start-Full stage'; END IF;
  INSERT INTO life.workspace_start_full_receipts(
    run_id,stage_number,checkpoint_file_id,checkpoint_sha256,
    source_fingerprint,source_refs)
  VALUES(p_run_id,p_stage,p_checkpoint_file_id,p_checkpoint_sha256,
         p_source_fingerprint,p_source_refs);
  UPDATE life.workspace_start_full_runs SET
     state=CASE WHEN p_stage=v_limit THEN 'COMPLETED' ELSE 'IN_PROGRESS' END,
     updated_at=now() WHERE run_id=p_run_id;
  RETURN p_stage;
END $life$;

-- Avoid exposing write tables or procedures directly to any untrusted MCP
-- reader or n8n role. Operational writer role requires later explicit policy.
REVOKE ALL ON life.workspace_start_full_runs,
  life.workspace_start_full_receipts,life.workspace_activity_journal,
  life.workspace_context_handoffs,life.workspace_knowledge_links FROM PUBLIC;
REVOKE ALL ON FUNCTION life.record_start_full_receipt(
 uuid,smallint,text,text,text,jsonb) FROM PUBLIC;

COMMIT;