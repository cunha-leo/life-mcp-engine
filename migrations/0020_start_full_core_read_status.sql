-- LIFE M4.7 — read-only Start-Full status for the single authorized core workspace.
-- No workflow/user input can select an arbitrary workspace or execution.
BEGIN;

CREATE OR REPLACE FUNCTION life.get_start_full_status_core_scoped()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $$
  SELECT jsonb_build_object(
    'workspace_key','core.registry',
    'protocol','v1.6',
    'scope','CORE_READ_ONLY',
    'run_id', r.run_id,
    'execution_id', r.execution_id,
    'adapter_id', r.adapter_id,
    'state', COALESCE(r.state,'NOT_STARTED'),
    'completed_stages',COALESCE(x.n,0),
    'next_stage',CASE
      WHEN COALESCE(x.n,0) >= 12 THEN NULL
      ELSE COALESCE(x.n,0)+1
    END,
    'scope_fingerprint',r.scope_fingerprint,
    'last_updated',r.updated_at,
    'status_source','POSTGRESQL_LIVE'
  )
  FROM (SELECT 1) anchor
  LEFT JOIN LATERAL (
    SELECT run_id,execution_id,adapter_id,state,scope_fingerprint,updated_at
    FROM life.workspace_start_full_runs
    WHERE workspace_key='core.registry' AND protocol_version='v1.6'
    ORDER BY started_at DESC,run_id DESC LIMIT 1
  ) r ON TRUE
  LEFT JOIN LATERAL (
    SELECT count(*)::integer AS n FROM life.workspace_start_full_receipts
    WHERE run_id=r.run_id
  ) x ON TRUE;
$$;
REVOKE ALL ON FUNCTION life.get_start_full_status_core_scoped() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.get_start_full_status_core_scoped()
TO life_mcp_app;
COMMIT;
