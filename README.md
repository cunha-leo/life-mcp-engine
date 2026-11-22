# LIFE MCP Engine

Motor independente de contexto, continuidade, roteamento e governança para ambientes de IA. O LIFE é o primeiro caso de aplicação, **não é sinônimo de UpexFlow**.

## Estado

**M1 em implementação.** Este repositório contém contratos iniciais, regras de autorização e testes locais. **Não** há banco PostgreSQL, Start-Full executável, integração com Drive, console web conectado, deploy, ou manutenção automática de documentos. Não marque funcionalidades como concluídas sem teste.

## Fontes de projeto

Blueprint aprovado: pacote **LIFE-MCP-MVP-BLUEPRINT-R6-2026-11-22** (backup externo, não versionado integralmente aqui por conter históricos privados). Caminho de continuidade: `docs/checkpoints/M1-BOOTSTRAP.md`. Referência: `docs/adr/0001-foundation.md`.

## Execução de testes

```powershell
cd C:\Dev\life-mcp-engine
py -m unittest discover -s tests -v
```

Para utilizar a ferramenta MCP de demonstração, após instalar o extra opcional `mcp`:
```powershell
py -m pip install -e ".[mcp]"
py -m life_mcp.mcp_server
```

O servidor de demonstração disponibiliza apenas `life_health` e `life_capabilities`. Não lê fontes do LIFE, não altera arquivos e não faz bootstrap.

## Arquitetura planejada (não implementada)

- Núcleo Python + SDK oficial MCP + FastAPI.
- PostgreSQL `life_mcp_db`, identidade e permissões por projeto.
- Activity Ledger e checkpoints persistentes com proveniência.
- Launchpad, Context Router, Assimilator E1–E11, Steward e Event Bridge.
- Console React/TypeScript sem chat ou IA interna.
- Testes controlados com ChatGPT, Work, Codex e outros adaptadores.

## Segurança

Não commitir credenciais, cópias integrais do Drive, dados pessoais nem pacotes históricos R. O Start-Full vigente exige autorização explícita; novas opções de autorização exigem revisão formal do protocolo. Nunca interpretar `UNKNOWN` como `NEW`.
