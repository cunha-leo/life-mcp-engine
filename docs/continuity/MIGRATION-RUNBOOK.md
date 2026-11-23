# Runbook LIFE — Migração planejada de VPS ou LIFE MCP

**Status: DOCUMENTADO, migração para nó alternativo NÃO ENSAIADA.**

1. Definir escopo e autorização: apenas LIFE MCP + DB ou VPS inteira (inclui outros serviços independentes).
2. Inventariar origem: EasyPanel, Docker/Swarm, PostgreSQL major e dados, redes, volumes, DNS/TLS, Authelia, repositórios/commits, jobs, dependências, bases de outros serviços, regras firewall e backups. Sem revelar senhas.
3. Ler START HERE, último R, índice de hashes, repositório GitHub, checkpoints, plano de mudanças e rollback.
4. Obter backup consistente e seguro dos dados e volumes, em armazenamento externo. Para PostgreSQL: `pg_dump -Fc` com credenciais/versão compatíveis, inspecionar `pg_restore --list`; também roles/globais e extensões conforme escopo. NÃO copiar diretório PGDATA ativo como se fosse backup consistente.
5. Preparar VPS destino em rede isolada: sistema, Docker/EasyPanel (ou alternativa aprovada), PostgreSQL compatível, volumes, rede, TLS, Authelia. Restaurar backup, recriar roles mínimas e **rotacionar segredos**.
6. LIFE MCP: EasyPanel App `ai-hub/life-mcp`, fonte `cunha-leo/life-mcp-engine`, branch `main`, `./Dockerfile`. Ambiente `LIFE_DATABASE_URL_FILE=/run/life-mcp/db.dsn`; bind de `/etc/life-mcp/credentials/db.dsn` da VPS para `/run/life-mcp/db.dsn`. Validar identidade/permissões do container no novo nó. Nunca inserir DSN no Git/R.
7. Antes do corte: executar `python -m life_mcp.db_smoke` no contêiner destino; verificar migrações, grants, ferramentas MCP, Authelia, rede interna e serviços adjacentes do escopo.
8. Planejar RPO/RTO e downtime. Interromper ou cercar escritas na origem, sincronizar diferença final, verificar invariantes/contagens e definir fonte única autoritativa. Replicação exige desenho/testes específicos.
9. Somente após sincronização e fencing efetivos, mover DNS/proxy/TLS e conectores. Observar TTL e conexões persistentes.
10. Monitorar aplicação, integridade, autenticação, logs e demais serviços. Rollback só com reconciliacão de escritas do destino e origem única de verdade; NUNCA reativar uma base defasada para escritas simultâneas.
11. Preservar origem por janela de estabilidade, atualizar START HERE, inventário, checkpoint, R e backups antes da desativação final.

Não declarar zero downtime ou migração validada sem ensaio real.
