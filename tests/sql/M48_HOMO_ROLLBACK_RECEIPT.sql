-- M4.8 TEST ONLY — transactional validation against production schema.
-- This file MUST be run by trusted VPS operator via psql -f, never by MCP user.
-- The full transaction is rolled back. No real Start-Full receipt is left behind.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL ROLE life_start_full_writer;
INSERT INTO life.workspace_start_full_runs
 (workspace_key,adapter_id,execution_id,protocol_version,scope_fingerprint,progress_folder_id)
VALUES ('core.registry','m48-homo-host','M48_HOMO_20261124_1652Z','v1.6',
 '6a2835269b3ae94ed9988338fa3a6703ec6c4dff53e9a5d680ac7ad64f244824',
 '1-moufmTsbsWu5-axhnvnVnFPpD47li-n')
RETURNING run_id AS homo_run_id \gset
SELECT life.record_start_full_receipt(
 :'homo_run_id'::uuid,1::smallint,
 '17gMQvg9OmvHI5BWnPibeOWVEK44xSnSR',
 'ba8af6401414040e93088c8a9c62446ee571e4d55c7a1236c7b79c3ca101ecb6',
 '6a2835269b3ae94ed9988338fa3a6703ec6c4dff53e9a5d680ac7ad64f244824',
 '["drive:1KseOhghqZYdBNQ1RPOm-v3evTZTJQ62G@7#6a2835269b3ae94ed9988338fa3a6703ec6c4dff53e9a5d680ac7ad64f244824"]'::jsonb
) AS stage_inserted;
SELECT count(*) AS receipt_in_uncommitted_transaction
 FROM life.workspace_start_full_receipts
 WHERE run_id=:'homo_run_id'::uuid;
SELECT state AS intermediate_state FROM life.workspace_start_full_runs
 WHERE run_id=:'homo_run_id'::uuid;
ROLLBACK;
SELECT 'M48_SQL_ROLLBACK_COMPLETE' AS evidence;
