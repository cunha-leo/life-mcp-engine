BEGIN;
CREATE OR REPLACE FUNCTION life.search_life_workspace_artifacts_scoped(search_term text, target_workspace_key text, requested_limit integer DEFAULT 10)
RETURNS TABLE (
 artifact_id text, workspace_key text, canonical_path text, artifact_kind text,
 title text, drive_file_id text, drive_parent_id text, lesson_ref text,
 subject text, revision_ref text, source_session_ref text, sha256 text
)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $function$
 SELECT a.artifact_id,a.workspace_key,w.canonical_path,a.artifact_kind,
        a.title,a.drive_file_id,a.drive_parent_id,a.lesson_ref,
        a.subject,a.revision_ref,a.source_session_ref,a.sha256::text
 FROM life.workspace_artifact_index a
 JOIN life.workspace_registry w ON w.workspace_key=a.workspace_key
 WHERE char_length(btrim(coalesce(search_term,''))) BETWEEN 2 AND 120
   AND a.workspace_key = target_workspace_key
   AND (
      strpos(lower(a.title),lower(btrim(search_term)))>0 OR
      strpos(lower(coalesce(a.subject,'')),lower(btrim(search_term)))>0 OR
      strpos(lower(a.tags::text),lower(btrim(search_term)))>0
   )
 ORDER BY a.created_at DESC,a.artifact_id
 LIMIT least(greatest(coalesce(requested_limit,10),1),20)
$function$;
REVOKE ALL ON FUNCTION life.search_life_workspace_artifacts_scoped(text,text,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.search_life_workspace_artifacts_scoped(text,text,integer) TO life_n8n_reader;
COMMIT;