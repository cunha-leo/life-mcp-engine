# LIFE — Contrato de execução para IA e operador

- Ler START HERE, índice de recuperação, último R, código e checkpoints antes de qualquer ação.
- Distinguir `ARCHIVED`, `PREPARED_NOT_INGESTED`, `INGESTION_PENDING`, `INGESTED`, `VALIDATED` com evidências específicas.
- Validar identidade, projeto, escopo e aprovação explícita para escrita, deploy, DNS e operações destrutivas.
- Preservar históricos e arquivos originais, hashes e proveniência; indexar por documento e seção, código, decisão, procedimento, evidência.
- Não despejar segredos em logs, ZIPs, Git ou planos. Recriar credenciais em nova VPS.
- Não confundir catalogação sintática com extração semântica de memória e persistência no PostgreSQL.
- Não habilitar APIs públicas de gravação no MCP antes de autenticação por cliente, guardas de permissão e isolamento validados.
- Exigir backup íntegro, corte sem split-brain, plano de rollback antes de migração.
- Pacotes R são checkpoints significativos; não um ZIP a cada mensagem. Arquivamento e ingestão permanecem independentes.
- Registrar passos, testes, decisões, incertezas e bloqueios para outros agentes.
