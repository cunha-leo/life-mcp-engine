-- Registrar a migração de grants pelo SHA-256 exato do arquivo aplicado.
INSERT INTO life.schema_migrations(version, source_sha256)
VALUES (
  'M2.1-ROLE-GRANTS-2026-11-22',
  '9cad2afc8f8cc5600304b7040afe0632fcc59336b7a453cafed34338f46dd62a'
)
ON CONFLICT (version) DO NOTHING;
