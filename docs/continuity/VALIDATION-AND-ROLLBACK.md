# LIFE — Validação, evidências e rollback

## Gates
- ZIP R íntegro por CRC; original imutável, SHA-256 e LATEST correspondente; confirmar sincronização remota Drive.
- Backup externo de PostgreSQL/volumes íntegro, restaurável em teste, RPO/RTO definidos.
- Runtime: EasyPanel como fonte do deploy; PostgreSQL migrations/roles, TLS/Authelia, MCP, redes e demais serviços conforme escopo.
- Migração: não permitir writes divergentes origem/destino, garantir sincronização/fencing, rollback com reconciliação.
- Ledger: distinguir evento criado de execução verificada; autorização e evidência verificável.
- Redeploy EasyPanel na VPS atual foi validado duas vezes; restauração numa VPS alternativa NÃO foi validada.
