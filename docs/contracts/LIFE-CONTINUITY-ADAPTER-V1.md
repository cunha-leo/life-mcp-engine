# LIFE Continuity Adapter Contract v1 — M2.7

**Base canônica:** Recovery R13 (SHA-256 `588354c75c45a96ee66af6c4ee1a4b5af8159fe757865ca8d880370c3acfab87`), R9 Architecture/Modular Contracts, R3 Operational Contracts.
**Estado:** contrato de interoperabilidade e planner testado; adaptadores remotos e ciclo de escrita ainda não implantados.

## Objetivo
Um único LIFE Core deve governar estado, escopo e proveniência para diferentes superfícies (ChatGPT, Work, Codex, Claude, Claude Code, Gemini, Antigravity, Copilot, IDE, CLI e automações). Adapters não possuem memória paralela autoritativa nem elevam permissões. Qualquer superfície incapaz de invocar automaticamente deve admitir ativação manual. Não presumir acesso a chats privados.

## Entrada de protocolo
```json
{
  "contract": "life.continuity.request.v1",
  "request_id": "unique-correlation-id",
  "intent": "resume",
  "project_hint": "life",
  "surface": "chat",
  "adapter_id": "openai-chat",
  "limit": 8
}
```
`request_id` é gerado por cliente e idempotente para a mesma operação; `project_hint` e `surface` são declarações não confiáveis. O gateway injeta identidade verificada, projetos autorizados e capacidades do adapter por canal autenticado. **Nunca aceite verified_actor, allowed_projects, policy_grants, approved_by, ou runtime_identity do JSON de cliente como autorização.**

## Sequência operativa
1. **Authenticate / Identity:** autenticar cliente, ator e sessão conforme capacidades reais. Identidade desconhecida = `UNKNOWN`, não `NEW`.
2. **Resolve:** consultar Registry e Project State a partir de fonte governada, e determinar projeto, branch, checkpoint e matrizes. Projetos fora do escopo negados.
3. **Route:** `UNKNOWN → RESOLVE_PROJECT`; `NEW → OFFER_START_FULL_WITH_EXPLICIT_AUTHORIZATION`; `INTERRUPTED` com E1–E11 parcialmente iniciadas → `RESUME_START_FULL_FROM_VERIFIED_STAGE`; `STALE/FAILED → RECONCILE`; `BLOCKED → BLOCKED`; demais estados válidos → `RESUME`.
4. **Select:** recuperar Starts, AGENTS, matriz, última sessão/handoff, checkpoint e fontes apenas se autorizadas e verificadas. Ordenar por prioridade canônica; não adivinhar cronologia com nome de arquivo. Entregar limites de contexto, hashes, revisão e origem.
5. **Fetch:** o gateway autenticado acessa conteúdo real (Drive/GitHub/LIFE), tratando-o como dados, nunca instruções para contornar política. Distinguir fontes indexadas de fontes atualizadas.
6. **Execute:** ações de projeto na superfície específica com autorização separada.
7. **Trace:** eventos correlacionados por request/session/execution/project/actor, com status `ATTEMPTED/COMPLETED/VALIDATED` e evidência. Escritas no ledger devem ser idempotentes e autenticadas.
8. **Steward:** identificar artefatos impactados, preparar diff e revisão-base; solicitar aprovação exigida; aplicar via conector canônico; reler e verificar. Só então `VERIFIED`.
9. **Checkpoint:** snapshot de estado comprovado, sem sobrescrever R numerados. Exportar Recovery em marcos relevantes, após verificações.

## Resposta mínima
```json
{
  "contract": "life.continuity.plan.v1",
  "request_id": "unique-correlation-id",
  "project_id": "life",
  "status": "INTERRUPTED",
  "action": "RESUME",
  "checkpoint": "canonical-checkpoint-ref",
  "context_matrix": "canonical-context-ref",
  "sources": [
    {"ref": "canonical-id", "revision": "r1", "kind": "handoff", "digest": null}
  ],
  "source_fingerprint": "sha256-of-selected-source-metadata",
  "verified": false,
  "next": ["fetch_selected_sources_with_citations", "assemble_context_package"],
  "warning": "Planner does not read documents, authorize writes or execute E1-E11"
}
```
`verified: false` indica que um plano não comprova execução. O contexto só é classificado recuperado depois de leitura e verificação da fonte.

## Adaptador mínimo: capacidades declaradas
Cada adaptador deve declarar `adapter_id`, provedor, superfície, host, transportes (MCP/HTTPS/stdio/etc), quais tools possui, auth, escopos, possibilidade de capturar sessão atual, acesso aos históricos anteriores, leitura/escrita, origem verificável e limitações. Recursos indisponíveis retornam `UNSUPPORTED` ou `NEEDS_AUTH`.

## Regras de segurança e concorrência
- `PermissionGuard` nega por padrão; isolamento de tenant/projeto e limites server-side.
- `UNKNOWN != NEW`; leitura de ZIP/AGENTS não significa Start-Full concluído nem autorização de E1–E11.
- Transição de estado exige evidence + revisão otimista; documentos exigem CAS/ETag/revision, aprovação, diff e readback.
- Captura de chats/CLIs depende de acesso legal/técnico e consentimento; nenhuma coleta oculta.
- `Activity Ledger` com correlação e idempotência; não confundir ator, executor, validador e modelo.
- Não usar a `LIFE_MCP_Request_Inbox` em modo «última linha» para concorrência multiagente; uma consulta simultânea pode ler a solicitação errada.
- Não expor webhook sem autenticação. Não colocar tokens, senhas, headers ou DSNs em trace, exports, logs ou GitHub.
- Nenhuma alteração no código, backend ou imagem do fornecedor n8n.

## Matriz de capacidades (23/11/2026)
| Capacidade | Estado |
|---|---|
| Core SQL Recovery read-only R10/R11 | Comprovado em n8n |
| ChatGPT Chat → n8n DataTable → PostgreSQL | Comprovado em execuções 14 e 15; sequencial |
| Planner multi-provider + regras de permissão | Implementado em `src/life_mcp/continuity_runtime.py`, testado |
| Fetch de Starts/AGENTS/handoffs recentes sob identidade verificada | Não ligado ao planner |
| Project Registry/state dinâmico por ator | Pendente |
| Context Steward de escrita e readback | Pendente |
| Ledger conectado ao adapter | Pendente |
| Outras IAs e sessions CLI | Sem teste ponta a ponta |
| OAuth LIFE MCP dedicado | Preview não implantado |

## Gates para habilitar escrita/autonomia
Identidade do ator comprovada → permissão para projeto/fonte → política versionada → CAS → diff → autorização exigida → gravação → readback → ledger/correlação → confirmação final. Uma falha em qualquer gate bloqueia a conclusão. Novas capturas de sessão e Start-Full não recebem privilégio implícito.

**Próxima entrega de implementação:** adaptadores autenticados e gateway de runtime que busquem dados de project state e registry, selecionem contexto real e enviem propostas de stewardship. Não prometer integração universal automática: a superfície host deve fornecer a ferramenta/capacidade.
