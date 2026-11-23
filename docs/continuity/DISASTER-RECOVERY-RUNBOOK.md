# Runbook LIFE — Recuperação de desastre

**Status: DOCUMENTADO, restauração externa NÃO ENSAIADA.**

1. Ler `00-Core/Starts/START-HERE-LIFE-RECOVERY.md` no Drive; consultar `MemoryIA/Recovery/LIFE-MCP-LATEST.zip` e manifesto, conferir SHA-256.
2. Abrir incidente, definir escopo, pessoas autorizadas, RPO/RTO e último backup externo comprovadamente restaurável. Não destruir VPS/disco original.
3. Recuperar inventário, GitHub, commit implantado, checkpoints, redes, domínios, serviços, volumes, bancos e versões.
4. Provisionar VPS alternativa isolada, instalar Docker/EasyPanel/Authelia/PostgreSQL em versões compatíveis, proteger firewall e rede.
5. Restaurar backup de banco/volumes, roles e extensões conforme requisitos, com verificações de integridade e migração. **R não é backup do PostgreSQL**.
6. Opção B: criar/rotacionar senha do usuário LIFE; reprovisionar DSN protegido fora do Git/R e configurar bind persistente no EasyPanel. Verificar leitura sem permissões de escrita do app no arquivo de segredo.
7. Fazer deploy gerenciado pelo EasyPanel, não deixar mudança efêmera só em Swarm. Testar `life_mcp.db_smoke`, permissões, versão, Authelia, MCP, acesso e dados.
8. Com aprovação e validação, restaurar DNS/TLS/clientes; registrar incidentes, perdas, checkpoints, backups novos e R de correção.

**Bloqueador crítico:** sem backup real externo não há garantia de recuperar dados transacionais. O ZIP Recovery preserva conhecimento e instruções, não dados perdidos.
