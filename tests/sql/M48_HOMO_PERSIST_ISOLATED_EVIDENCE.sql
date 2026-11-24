-- M4.8 — isolated and auditable pilot only.
-- Precondition evidence: n8n #128 full exact readback, Drive item
-- 17gMQvg9OmvHI5BWnPibeOWVEK44xSnSR independently read via Drive API.
-- The source SHA-256 was previously verified on the authenticated VPS.
-- Productive E1-E12 remains NOT_STARTED / ZERO RECEIPTS.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL ROLE life_start_full_writer;
INSERT INTO life.start_full_homologation_evidence(
 workflow_id,n8n_execution_id,actor_provenance,folder_id,checkpoint_id,
 checkpoint_content_sha256,source_file_id,source_sha256,drive_exact_readback
) VALUES(
 'KZj1JRNqpYWwjXlE','128','ssh:trusted-vps-admin',
 '1-moufmTsbsWu5-axhnvnVnFPpD47li-n','17gMQvg9OmvHI5BWnPibeOWVEK44xSnSR',
 '3ad20928909fa39e1dbfde7c3d69ca68d4bb945e3de7dba1bed3fcb2c17fa277',
 '1KseOhghqZYdBNQ1RPOm-v3evTZTJQ62G',
 '6a2835269b3ae94ed9988338fa3a6703ec6c4dff53e9a5d680ac7ad64f244824',
 true
)
ON CONFLICT(checkpoint_id) DO NOTHING;
SELECT count(*) AS pilot_evidence_rows FROM life.start_full_homologation_evidence
 WHERE checkpoint_id='17gMQvg9OmvHI5BWnPibeOWVEK44xSnSR'
   AND productive_stage_completed=false AND drive_exact_readback=true;
COMMIT;
SELECT (SELECT count(*) FROM life.workspace_start_full_receipts) AS productive_receipts,
       (SELECT count(*) FROM life.workspace_start_full_runs) AS productive_runs;
