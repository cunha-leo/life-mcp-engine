\set ON_ERROR_STOP on
BEGIN;
SET LOCAL ROLE life_start_full_writer;
INSERT INTO life.start_full_approval_nonces(issuer,nonce,expires_at)
VALUES ('vps:ssh-operator','M48_DIAGNOSTIC_NONCE_20261124',now()+interval '10 minutes')
ON CONFLICT(issuer,nonce) DO NOTHING RETURNING nonce;
ROLLBACK;
