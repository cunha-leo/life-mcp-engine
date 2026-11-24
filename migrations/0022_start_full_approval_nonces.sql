-- LIFE M4.8: durable one-time approvals; no human identity inferred
-- from a n8n Data Table or chat-authored request.
BEGIN;
CREATE TABLE IF NOT EXISTS life.start_full_approval_nonces(
  issuer text NOT NULL CHECK(length(issuer) BETWEEN 4 AND 128),
  nonce text NOT NULL CHECK(length(nonce) BETWEEN 4 AND 128),
  expires_at timestamptz NOT NULL,
  consumed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (issuer,nonce)
);
REVOKE ALL ON life.start_full_approval_nonces FROM PUBLIC;
GRANT INSERT, SELECT(nonce) ON life.start_full_approval_nonces
  TO life_start_full_writer;
DO $guard$
BEGIN
  IF has_table_privilege('life_n8n_reader',
      'life.start_full_approval_nonces','INSERT')
     OR has_table_privilege('life_mcp_app',
      'life.start_full_approval_nonces','INSERT')
  THEN RAISE EXCEPTION 'Untrusted MCP/n8n can consume identity tickets'; END IF;
END $guard$;
COMMIT;
