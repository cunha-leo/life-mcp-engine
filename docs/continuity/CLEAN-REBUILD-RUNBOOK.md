# LIFE — Reconstrução limpa (Clean Rebuild)

Status: documento operacional; **reconstrução em segunda VPS ainda não ensaiada**.

1. Definir se ambiente novo terá dados restaurados ou somente estrutura, e se envolve LIFE isolado ou toda VPS.
2. Registrar origem, código/commit, inventário, versões de OS, EasyPanel, Docker, PostgreSQL, Authelia, redes, DNS, firewall, volumes e serviços.
3. Preservar backups e reter origem, criar plano de rollback; não começar sem aprovação do escopo.
4. Provisionar ambiente isolado com rede, serviços e volumes compatíveis, usando código GitHub e a configuração EasyPanel documentada.
5. Se dados forem necessários, restaurar PostgreSQL/arquivos com backups consistentes e verificar extensões/roles. Não repetir DDL inicial em banco restaurado.
6. Regenerar segredos (opção B), configurar DSN em arquivo protegido e bind gerenciado pelo EasyPanel, nunca no Git/R.
7. Testar SQL, `life_mcp.db_smoke`, Authelia, ferramentas MCP, migrações, dados, DNS/proxy e componentes de outros projetos presentes no escopo.
8. Migrar tráfego somente com dados sincronizados, escrita cercada e autorização; manter rollback seguro sem split-brain.
9. Registrar evidências e atualizar checkpoint, Recovery, START HERE e manual.

O ZIP R preserva conhecimento e documentação, não substitui backup operacional.
