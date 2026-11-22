# ADR-0001 — Fundação M1

**Estado:** decisão de implementação inicial alinhada ao R6.

- Repositório privado independente `cunha-leo/life-mcp-engine`.
- Código local em `C:\Dev\life-mcp-engine`.
- Python >=3.11; SDK MCP opcional para primeiras ferramentas read-only.
- Contratos em stdlib, sem dependências para testes unitários de M1.
- Regras críticas de autorização aplicadas no servidor; default deny.
- `Start-Full` não é acionado pelo simples reconhecimento de um projeto. Aprovação explícita e revisão canônica são pré-requisitos.
- Estado, Ledger, checkpoints e identidade independem do chat.
- Banco `life_mcp_db` será criado somente após auditoria do PostgreSQL existente.
- Console e hospedagem planejados para fase posterior, com Authelia para humanos e autenticação MCP distinta.
- Separar M1 contratos e testes da implementação de M2 storage.
