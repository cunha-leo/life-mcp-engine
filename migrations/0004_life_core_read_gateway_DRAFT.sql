-- M2.6 DRAFT ONLY: limited LIFE Core Recovery reader. NOT DEPLOYED.
-- Execute only after backup, isolated restore tests and access/security review.
-- Does not grant life_mcp_app any additional privileges.
BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='life_mcp_reader') THEN
        CREATE ROLE life_mcp_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;
END
$$;

-- SECURITY DEFINER is limited to one canonical recovery project.
-- Do not accept a caller-provided project ID or source UUID in this proof of scope.
CREATE OR REPLACE FUNCTION life.search_life_core_recovery(
    p_term text,
    p_limit integer DEFAULT 10
)
RETURNS TABLE(
    artifact_revision_id uuid,
    source_ref text,
    revision_ref text,
    heading text,
    category text,
    excerpt text,
    segment_sha256 char(64)
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path=pg_catalog
AS $$
BEGIN
    IF p_term IS NULL OR char_length(btrim(p_term)) NOT BETWEEN 2 AND 150 THEN
        RAISE EXCEPTION 'Search term length invalid' USING ERRCODE='22023';
    END IF;
    IF p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 20 THEN
        RAISE EXCEPTION 'Limit invalid' USING ERRCODE='22023';
    END IF;

    RETURN QUERY
    SELECT r.artifact_revision_id, a.canonical_ref, r.revision_ref,
           s.heading, s.category, left(s.content,500) AS excerpt, s.segment_sha256
    FROM life.artifact_segments s
    JOIN life.artifact_revisions r ON r.artifact_revision_id=s.artifact_revision_id
    JOIN life.artifacts a ON a.artifact_id=r.artifact_id
    JOIN life.projects p ON p.project_id=a.project_id
    JOIN life.ingestion_sources src ON src.source_id=a.source_id
    WHERE p.project_key='LIFE-CORE-RECOVERY'
      AND p.domain='LIFE'
      AND src.source_kind='recovery_zip'
      AND src.source_key LIKE 'RECOVERY:%'
      AND src.canonical_scope='LIFE-CORE-RECOVERY'
      AND to_tsvector('simple',s.content) @@ plainto_tsquery('simple',p_term)
    ORDER BY s.created_at DESC,s.segment_id
    LIMIT p_limit;
END
$$;

REVOKE ALL ON FUNCTION life.search_life_core_recovery(text,integer) FROM PUBLIC;
GRANT USAGE ON SCHEMA life TO life_mcp_reader;
GRANT EXECUTE ON FUNCTION life.search_life_core_recovery(text,integer) TO life_mcp_reader;
-- IMPORTANT: NO SELECT on underlying tables for life_mcp_reader.
-- NO login role/password is provisioned by this migration.
-- Manual operator must create dedicated login and authorize it separately,
-- after authenticating the OAuth user in a trusted service.
COMMIT;
