-- M5.3 provenance compatibility fix: retain descriptive, non-authorizing client labels.
-- Does not change identities, authentication, authorization, or MCP schemas.
BEGIN;
DO $migration$
DECLARE
  definition text;
  old_fragment text := $old$ v_client := lower(left(trim(coalesce(v_context->>'client','')),32));
 IF v_client !~ '^[a-z0-9][a-z0-9._-]{1,31}$' THEN v_client := 'unknown'; END IF;$old$;
  new_fragment text := $new$ v_client := lower(left(trim(coalesce(v_context->>'client','')),80));
 IF v_client !~ '^[a-z0-9][a-z0-9._ /:+-]{1,79}$' THEN v_client := 'unknown'; END IF;$new$;
BEGIN
  SELECT pg_get_functiondef('life.capture_agent_identity_v2(text,text,text,text,text,text,text,bigint)'::regprocedure)
  INTO definition;
  IF position(old_fragment in definition)=0 THEN
    IF position(new_fragment in definition)>0 THEN
      RAISE NOTICE 'M5.3 client compatibility rule already applied';
      RETURN;
    END IF;
    RAISE EXCEPTION 'Unexpected capture_agent_identity_v2 function body; refusing blind replacement';
  END IF;
  EXECUTE replace(definition,old_fragment,new_fragment);
END;
$migration$;
COMMIT;
