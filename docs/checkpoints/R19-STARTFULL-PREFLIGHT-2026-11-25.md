# LIFE MCP Engine — R19 FULL | Fechamento do diagnóstico Start-Full

Data: 2026-11-25. Escopo: integridade da continuidade multiprovedor + correção da validação de concorrência no preflight E1–E12.

## Alteração aplicada
- Central n8n ID `5D3heJuEuFNM8iLh`, versão publicada `890883b3-f39b-4eac-818b-f3148514c3de`.
- Nó `11 · Start-Full preflight E1–E12` passou a obter `request_id`, `claim_token`, `queue_id` do nó real `M5.4 · Reservar inbox atomico`.
- Se o `request_id` da reserva não coincide com o pedido, o preflight agora falha: `STARTFULL_ATOMIC_QUEUE_CORRELATION_FAILED`.
- Quando há reserva comprovada, o resultado apresenta `atomic_queue.status=VERIFIED_M5_4`, com o ID da fila e sem expor o token.
- Retirado somente o bloqueio obsoleto `queue`, que alegava seleção não-atômica pela última linha da Data Table.
- Não foram modificadas as permissões da Central, papéis do PostgreSQL, credenciais, scripts de escrita, plugins ou Recovery R18.

## Testes realizados
- n8n execução manual 245: `r19-startfull-preflight-20261125-a`; terminou `success`.
- `atomic_queue.status=VERIFIED_M5_4`; `queue_id=339`; `request_id` correspondente; `claim_token_present=true`.
- Resposta `START_FULL_EXECUTOR_NOT_READY`, `read_only=true`, `write_performed=false`, `start_full_executed=false`.
- Cinco pré-requisitos reais permaneceram no resultado como pendentes.

## Matriz dos cinco pré-requisitos produtivos
| Código | Estado após R19 | O que exige para ativar com segurança |
|---|---|---|
| identity | PENDENTE | Principal de execução autenticado, identidade verificada e concessão explícita de escrita; `agent_context` é apenas declarado |
| scope | PENDENTE | Manifesto completo de fontes E1–E12, com IDs, versões, autorizações e evidência vinculados à execução |
| vision | PENDENTE | Leitura direta integral de arquivos, inclusive inspeção de imagens, com evidências e limites verificáveis |
| writer | PENDENTE | Serviço autenticado com papel PostgreSQL de menor privilégio; papel NOLOGIN não pode simplesmente ser ativado sem modelo de autorização |
| orchestration | PENDENTE | Orquestrador/worker confiável com identidade, checkpoint por etapa, retries e recibos verificáveis |
| queue | RESOLVIDO | M5.4 PostgreSQL: request_id, claim_token, FOR UPDATE SKIP LOCKED; execução 245 |

**Importante:** o R19 documenta o estado e não afirma que E1–E12 tenha sido executado. A autorização anterior para reparar o preflight não equivale à autorização para criar um executor privilegiado que possa operar em todos os workspaces.

## Evidências de integração multiprovedor
- Antigravity executou Launchpad 239, /resume 241, /recovery 242, ajuda 243 e preflight 244 com `request_id` correlacionado. O preflight 244 apontou a fila incorretamente; corrigido e comprovado pela execução 245.
- Claude validou `/life` e `/resume` nas execuções 233 e 234; Recovery R18 reconhecido; autoria registrada.
- ChatGPT e Claude mantêm os conectores n8n existentes; não foi criado outro MCP.

## Recovery e rastreabilidade
- Predecessor imutável R18: SHA-256 `2eaea33e1c885fb95803e1794dd6e442753e7cf4180f9e826dd5df2754db4e94`.
- R19 incorpora o R18 integralmente, sem sobrescrever seus arquivos, e acrescenta snapshot de código, workflow publicado e relatório de pendências.
- Recovery FULL não deve ser anunciado `VALIDATED` até ser enviado ao Drive, lançado no manifesto canônico, ingerido pelo Recovery Worker e confirmado no PostgreSQL.
- A observação de continuidade deve ser atualizada somente depois da ingestão comprovada.

## Rollback
Publicação anterior da Central: `2fdf9895-5251-4d47-975a-53c04bcb109a`. Restabelecer aquela versão pela trilha do n8n, sem restaurar bancos ou apagar o R19.
