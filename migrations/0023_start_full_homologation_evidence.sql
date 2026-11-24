-- M4.8 isolated *homologation evidence*; NEVER an E1-E12 receipt.
-- Writer is a NOLOGIN role; only a trusted VPS administrator can SET ROLE
-- for the controlled pilot. Chat/n8n reader has no insert permission.
BEGIN;
CREATE TABLE IF NOT EXISTS life.start_full_homologation_evidence(
  evidence_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workflow_id text NOT NULL CHECK(length(workflow_id) BETWEEN 8 AND 128),
  n8n_execution_id text NOT NULL CHECK(length(n8n_execution_id) BETWEEN 1 AND 128),
  actor_provenance text NOT NULL CHECK(length(actor_provenance) BETWEEN 8 AND 128),
  folder_id text NOT NULL CHECK(length(folder_id) BETWEEN 8 AND 256),
  checkpoint_id text NOT NULL CHECK(length(checkpoint_id) BETWEEN 8 AND 256),
  checkpoint_content_sha256 char(64) NOT NULL CHECK(checkpoint_content_sha256 ~ '^[0-9a-f]{64}$'),
  source_file_id text NOT NULL,
  source_sha256 char(64) NOT NULL CHECK(source_sha256 ~ '^[0-9a-f]{64}$'),
  data_kind text NOT NULL DEFAULT 'HOMOLOGATION_ONLY'
    CHECK(data_kind = 'HOMOLOGATION_ONLY'),
  productive_stage_completed boolean NOT NULL DEFAULT false
    CHECK(productive_stage_completed = false),
  drive_exact_readback boolean NOT NULL CHECK(drive_exact_readback = true),
  recorded_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(checkpoint_id)
);
REVOKE ALL ON life.start_full_homologation_evidence FROM PUBLIC;
GRANT INSERT,SELECT ON life.start_full_homologation_evidence TO life_start_full_writer;

CREATE OR REPLACE FUNCTION life.get_latest_start_full_homologation()
RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path TO pg_catalog,life AS $function$
SELECT COALESCE(
 (SELECT jsonb_build_object(
   'evidence_type','HOMOLOGATION_ONLY',
   'evidence_id',evidence_id,
   'n8n_execution_id',n8n_execution_id,
   'workflow_id',workflow_id,
   'checkpoint_file_id',checkpoint_id,
   'folder_id',folder_id,
   'checkpoint_sha256',checkpoint_content_sha256,
   'drive_exact_readback',drive_exact_readback,
   'productive_stage_completed',productive_stage_completed,
   'recorded_at',recorded_at)
  FROM life.start_full_homologation_evidence
  ORDER BY recorded_at DESC,evidence_id DESC LIMIT 1),
 jsonb_build_object('evidence_type','HOMOLOGATION_ONLY',
                    'status','NOT_RECORDED',
                    'productive_stage_completed',false)
);
$function$;
REVOKE ALL ON FUNCTION life.get_latest_start_full_homologation() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION life.get_latest_start_full_homologation() TO life_n8n_reader;
COMMIT;
