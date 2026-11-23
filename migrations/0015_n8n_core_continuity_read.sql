-- M3.6: minimal read-only entry to core.registry continuity in the existing
-- n8n Central. Do not expose personal/venture workspaces without actor ACL.
BEGIN;
CREATE OR REPLACE FUNCTION life.get_core_continuity_scoped(p_workspace_key text)
RETURNS TABLE (
 workspace_key text, checkpoint_version bigint, summary text,
 next_action text, checkpoint_sha256 text, evidence_status text,
 recorded_at timestamptz, last_recovery text
)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $life$
BEGIN
  IF p_workspace_key IS DISTINCT FROM 'core.registry' THEN
    RAISE EXCEPTION 'Core continuity only; other workspaces need verified actor grants';
  END IF;
  RETURN QUERY
   SELECT w.workspace_key,h.version,h.summary,h.next_action,
          trim(h.checkpoint_digest)::text,h.external_status,h.recorded_at,
          (SELECT split_part(r.recovery_key,':',1)
             FROM life.recovery_packages r
             WHERE r.recovery_key ~ '^R[0-9]+:'
             ORDER BY split_part(split_part(r.recovery_key,':',1),'R',2)::int DESC,
                      r.created_at DESC LIMIT 1)
   FROM life.workspace_registry w
   LEFT JOIN LATERAL (
     SELECT c.version,c.summary,c.next_action,c.checkpoint_digest,
            c.external_status,c.recorded_at
     FROM life.workspace_context_handoffs c
     WHERE c.workspace_key=w.workspace_key
     ORDER BY c.version DESC LIMIT 1
   ) h ON true
   WHERE w.workspace_key=p_workspace_key;
END
$life$;

REVOKE ALL ON FUNCTION life.get_core_continuity_scoped(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION life.get_core_continuity_scoped(text) FROM life_mcp_app;
GRANT EXECUTE ON FUNCTION life.get_core_continuity_scoped(text) TO life_n8n_reader;
COMMIT;