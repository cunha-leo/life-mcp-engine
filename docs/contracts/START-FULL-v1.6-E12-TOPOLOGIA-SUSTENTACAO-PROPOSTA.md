# Proposta de extensão — Start-Full v1.6 · E12 (23/11/2026)

**Estado:** E12 proposto e contratado em código; não modifica o documento histórico `START_FULL_IA_NOVA_v1.5.md`, não executa Start-Full nem habilita acesso automático à VPS. As etapas E1–E11 permanecem inalteradas. **Fonte primária:** texto integral da §5 do Start-Full v1.5, R15 FULL e `START-HERE-LIFE-RECOVERY.md`.

## Problema que E12 resolve

E1–E11 cobrem identidade LIFE, Starts, Career, Mobility, UpexFlow e estudos Automation. Falta uma etapa transversal de **topologia técnica e sustentação**: uma IA pode conhecer a empresa e seus estudos, mas não saber onde procurar o último pacote R, os scripts de CLI, os fluxos n8n, o repositório vivo ou a situação do PostgreSQL.

## E12 — Topologia Operacional, Recovery e Sustentação

Esta etapa deverá produzir um **mapa verificado de localizações, versões e procedimentos**, sem copiar segredos nem ler indiscriminadamente backups de sessões de terceiros. Por regra, identificações de recursos e manuais acessíveis são lidos como contexto; análise profunda de incidentes, logs e acesso SSH acontecem *somente quando houver problema e permissão*.

1. **Registry e Starts:** `LIFE/00-Core/Registry/REGISTRY.json` (Drive ID `1fONiJeoXFYU_2snMvQSWWOwPnjYoW0v4`), navegação canônica e `LIFE/00-Core/Starts/START-HERE-LIFE-RECOVERY.md` (ID `1vkjGh8BcSdcjz2hbOUjvrC4IOzJMCOXa`).
2. **Recovery técnico:** `LIFE/00-Core/MemoryIA/Recovery` (ID `1KlNj8yn8l3nymlkivxAnhqshBZQJi0-N`). Ler `RECOVERY-MANIFEST.json`, verificar última versão e hash, `LEIA-PRIMEIRO`, `HANDOFF-FULL`, e localizar `LIFE-MCP-LATEST.zip`. **Não fixar R15 como eterno último pacote** e não considerar ZIP substituto do PostgreSQL vivo.
3. **AI Tooling:** `LIFE/03-Knowledge/AI-Tooling` (ID `1uxuZcYOyZLmtX8dBYtAlCQINefchkOW9`) com Antigravity, Claude, CodexCLI, CopilotCLI, DesktopCommanderRemote e Research-History. Os procedimentos e configurações técnicas são material de referência; não reler exports brutos de chats ou arquivos sensíveis indiscriminadamente. Ingestão de sessões e memória histórica têm outra política.
4. **Código:** repositório GitHub `cunha-leo/life-mcp-engine`, `main` como código vigente; contrastar com snapshots dentro de R, que são históricos. Ler contratos, migrações, testes e checkpoints, inclusive M3.1/M3.2.
5. **Automação:** n8n `LIFE MCP — Central de operações`, ID `5D3heJuEuFNM8iLh`, único workflow LIFE ativo confirmado em 23/11/2026. Verificar execuções reais, estado publicado, mapeamentos e erros do ramo; não editar software do fornecedor.
6. **Persistência:** PostgreSQL `life_mcp_db`, schema `life`. Verificar os registros, estados, evidence_refs, Activity Ledger, workspaces, lineage e dados vigentes; `R15` catalogado **não** significa que o motor de sessão esteja concluído.
7. **Infraestrutura:** VPS Hostinger + EasyPanel, serviço `ai-hub/life-mcp`, publicação em `https://lifemcp.upexflow.com` (Authelia), configurações de deployment aprovadas e backups verificáveis. Proibir acesso a segredos fora de canal apropriado e não testar mudanças destrutivas como diagnóstico inicial.
8. **Proveniência cruzada:** indicar se o item pertence à memória operacional, pacote R, fonte de curso, configuração CLI, implementação em produção ou hipótese; registrar hashes e estados e respeitar limites de domínio.

## Diagnóstico adaptativo: a IA também pode sustentar o LIFE

Quando o usuário relata erro ou o monitoramento identifica inconsistência:

**Classificar incidente → localizar escopo canônico → consultar R mais recente e documentação viva → comparar GitHub/deploy real → inspecionar logs/endpoint autorizados → correlacionar request_id no n8n e no banco → reproduzir a falha → identificar causa provável/evidência → propor remediação mínima → realizar correção somente com autorização e backup quando necessário → validar readback → registrar Activity Ledger, checkpoint e handoff.**

O acesso às ferramentas é **por capacidade autenticada**, não por simples menção à VPS numa conversa; o mapa E12 orienta *onde* procurar, não concede permissão. Ações de risco merecem validação apropriada.

## Critério de conclusão E12

Gravar um checkpoint com: 8 fontes/áreas com IDs (ou bloqueios explícitos), versões e datas observadas, limites de acesso, localização do pacote R mais recente, pontos de diagnóstico e diferenças entre o R e o estado vivo. Se uma das fontes não estiver verificável, marcar etapa PARCIAL, nunca COMPLETED silenciosamente.

## Relação com E1–E11 e o Launchpad

O catálogo tipado `src/life_mcp/start_full_scope.py` preserva E1–E11 e acrescenta E12 proposta. O executor da versão nova terá de suportar até E12 com etapas persistidas, receipts e retomada da última etapa concluída. Não recomeçar E1 em novo chat nem transformar E12 em execução de incidentes automática. Em sessões novas, Launchpad oferece Resume, Últimas atividades, Último R, Start-Full e texto livre, que compartilham o mesmo contexto autenticado.

**Importante:** esta proposta não reescreve retrospectivamente o protocolo v1.5, não apresenta E12 como já assimilada, e não afirma que os módulos MCP em produção já realizem essas leituras integradas.
