# LIFE MCP Engine — RFU consolidado / Handoff de continuidade
**Data:** 2026-11-23 · **Marco:** M2.9 · **Estado:** código versionado, integração de leitura ChatGPT/n8n demonstrada, gestão automática documental ainda não implantada.
**Predecessor:** Recovery R13 SHA-256 `588354c75c45a96ee66af6c4ee1a4b5af8159fe757865ca8d880370c3acfab87`.
**Repo:** https://github.com/cunha-leo/life-mcp-engine · commit funcional M2.9 inicial `48df056`.

## PROPÓSITO CENTRAL, NÃO NEGOCIÁVEL
LIFE não é um chatbot de código nem um repositório de ZIPs; é o núcleo independente de fornecedor para governar contexto, memória, fontes, decisões, cursos, projetos, sessões, artefatos, eventos, documentos, checkpoints e recuperação. ChatGPT/Work/Codex, Claude, Gemini, Copilot e futuros clientes acessam o MESMO núcleo por adaptadores autenticados. O usuário deve estudar, investigar, criar e agir no chat, sem ficar preenchendo manualmente documentos, índices, AGENTS, handoffs ou pastas.

## DRIVE CANÔNICO CONFIRMADO NESTA SESSÃO
Raiz LIFE id `1nP_wcNgtjLYheJJ_6S63b5r-frwWEW69`.
`00-Core` contém Manifesto, Starts, Start-Full, MemoryIA e Registry (Registry id `1RDnn3bkLypfhzwDUI8ieqVQ927WdQouY`).
`03-Knowledge` id `1tq6JTHjdOLa1O0m2GZNOkFMMMnbLNLr7`: Courses (id `1T31AdDoxOfWfk43rPJSmUroKZqf8mgqs`), Formal-Education, Exploration (id `18R6q3n8EK-y2boVR7eTQkYdk3RR1hjoB`).
Exploration tem Automation (`1ApCyII7gANBYjCLtvLYhACV8CAa3xx-_`), Systems (`1BJ6CPsMdLJqGcpEtjqEBbV0rTlPxgRPX`) e MKD (`1vIXq5CvL1Avfsbk7E_wzLhg-ERymioVA`).
Automation já tem: MDA-Luciana Papini, AutomatikLabs-Rafael Melgaço, Comunidade Pixel, 04-Biblioteca. Em AutomatikLabs/Tomik há pastas reais de aulas/transcrições, prints e mapa CRM. Systems já tem `SaaS-Comunidade A` e aulas/transcrições/PDFs.
`04-Ventures/UpexFlow` id `1YJ9Ac3YCma9lODRFgud2WOBOBxYlAN5N` com Hub, Products e Projects. `01-Personal/Personal-Projects` já existe.
Fontes de navegação: `LIFE/LEIA-PRIMEIRO.md`, `00-Core/Registry/REGISTRY.json`, `CANONICAL_NAVIGATION_LIFE_v2.1.3.md`, Starts locais e AGENTS da área. IDs são identidades estáveis; paths não são permissão. NÃO INVENTAR `90-Recovery` em cada curso: a política de pacotes por workspace ainda precisa ser normalizada.

## DECISÕES APROVADAS NESTA CONVERSA
1. Um LIFE Core, várias áreas, projetos, cursos e sessões. Destinos existentes são preservados. Novos estudos podem ser propostos como subpastas sob Automation/Systems/MKD, Courses, Formal-Education, Personal-Projects ou Ventures conforme intenção; situações ambíguas pedem UMA confirmação de destino; destino aprovado torna-se persistente.
2. Launchpad ou conversa livre são portas equivalentes. Retomada identifica workspace/projeto, estado, último checkpoint e material pertinente. `UNKNOWN != NEW`.
3. Para projeto comprovadamente NOVO e sem memória, usuário APROVOU inicialização automática do Start-Full por política permanente, sem pedir ordem repetitiva. Não equivale a iniciar E1–E11 em toda conversa; não criar dados sem projeto, identidade e política confirmados. O texto histórico Start-Full v1.5 ainda contém regra anterior de ativação expressa, devendo ser reconciliado em revisão normativa, sem reescrever arquivos históricos.
4. Chat deve criar infográficos, flashcards, resumos, mockups e outros outputs, salvar o ARTEFATO original autorizado no Drive canônico, registrar Drive file ID/revisão/hash, associar a aula, curso, sessão, origem, assunto e tags no PostgreSQL. A IA deve mais tarde encontrar e recuperar o arquivo/preview, inclusive por descrição imprecisa, assunto, aula, e devolver no chat usando capacidade da plataforma (inline quando disponível, link quando não).
5. Ao perguntar `como está a estrutura do curso hoje?`, consultar listagem ATUAL do Drive, não apenas banco ou memorando antigo; cruzar com estado no banco.
6. Cada sessão deve gerar eventos úteis, diferenciar hipótese/descoberta/decisão/executado/validado, atualizar estado e documentos pertinentes conforme política, controlar conflitos por revisão e confirmar leitura de retorno. Não transformar qualquer conversa solta em decisão nem obrigar AGENTS para cada aula.
7. Recuperações R numeradas consolidadas continuam imutáveis. Recovery do ENGINE permanece em `00-Core/MemoryIA/Recovery`; recuperação de área/projeto deve ter política definida sem criar pastas arbitrárias. PostgreSQL é memória operacional; Drive é store documental canônico; ZIP não substitui memória viva.
8. Fornecedor n8n é intocável: sem patches em aplicação, imagem ou backend; usar workflows/credenciais/adaptadores que controlamos.
9. Captura de conversas e anexos depende de capacidades reais e permissões dos provedores; não presumir acesso universal a chats privados.

## O QUE ESTÁ REALMENTE FUNCIONANDO
- PostgreSQL LIFE em VPS `srv1091328` e Recovery R10/R11 indexado; função `life.search_life_core_recovery(text,integer)`, credencial n8n leitura restrita; consulta via ChatGPT n8n validada em execuções #14 e #15.
- n8n workflow ÚNICO visível: `LIFE — Consulta Recovery via ChatGPT` ID `jodbLKLveAsVEf9f`. DataTable `LIFE_MCP_Request_Inbox` ID `tr8njzO9WsAzqyyB`. Workflows anteriores bAjdxTejlIvC3GWk e eLtQuCz4ojOUdf2l ARQUIVADOS, não permanentemente apagados.
- Workflow n8n atual usa última linha, é sequencial/provisório e NÃO suporta concorrência multiagente segura.
- M2.7: `continuity_runtime.py`, `continuity_service.py`, contrato portável.
- M2.8: `postgres_registry.py`, `recovery_zip_sources.py`, `file_sources.py`, `discovery_service.py`, `continuity_gateway.py`. Leitura local do ZIP R13 REAL, hash verificado, 4 fontes retornadas em modo DISCOVERY; banco real mostrou projeto `LIFE-CORE-RECOVERY` existente sem branch nem Project State e 0 checkpoints. Não inventar que há retomada de estado.
- M2.9: `workspace_routing.py` (pastas reais), `launchpad_policy.py` (auto Start-Full quando comprovado NEW e policy aprovada), `artifact_catalog.py` (SQLite durável local), `artifact_service.py` (store→readback→index + fetch), `google_drive_artifacts.py` (porta Google Drive v3 com OAuth injetado), `postgres_artifact_catalog.py` (porta preparada), `session_steward.py` (eventos de sessão idempotentes + steward CAS/readback). Migração `migrations/0005_workspace_artifact_catalog_DRAFT.sql` NÃO aplicada.
- Testes Windows `C:\Dev\life-mcp-engine\.venv\Scripts\python.exe -m pytest -q C:\Dev\life-mcp-engine\tests` → **129 passed, 1 warning** até esta versão; 1 warning depreciação Starlette TestClient. Teste de artefato com Drive de prova, catálogo SQLite reaberto, localização por aula/tema, integridade e permissão. Simulação multi-agente NÃO é teste real Claude/Gemini.
- Git main sincronizado na data desta sessão com `48df056` e atualizações posteriores de checkpoint.

## LIMITES ATUAIS (NÃO SIMULAR SUCESSO)
- Novos módulos M2.7–M2.9 ainda NÃO implantados no serviço LIFE da VPS; endpoints autenticados de leitura/escrita não foram publicados.
- Driver Google Drive usa cliente OAuth INJETADO; testes do upload/recuperação com FakeDrive; não testado upload real ponta a ponta, nem apresentação automática de anexo em todos provedores.
- Migração SQL 0005 apenas draft; nenhum catálogo de artefatos/estado M2.9 foi criado no PostgreSQL de produção.
- Faltam autenticação efetiva por cliente, autorização em nível de workspace, grants de DB, gateway seguro, correlation ID para n8n e proveniência de sessões.
- Falta captura de anexos original em cada superfície, atualização automática de documentos reais do Drive com ETag/CAS e retry/outbox idempotente, integração do Activity Ledger PostgreSQL, geração de Recovery por workspace e Start-Full E1–E11 orquestrado com checkpoints persistentes.
- Não houve alteração destrutiva, criação de pastas em cursos, atualização automática de AGENTS ou mudanças no n8n fornecedor.

## PLANO DE ENTREGA COMPLETO — PRIORIZAÇÃO DE GATES
**A. Persistência real:** revisar/aplicar DDL 0005 com backup e permissões estritas, povoar Registry de workspaces pelos IDs Drive reais e criar estado/branch LIFE com prova da continuidade, sem converter rótulo geral em checkpoint fictício.
**B. Autenticação e endpoint:** conectar OAuth/OIDC ou serviço interno autenticado ao `prepare_continuity`, catálogo, busca de artefatos e listagem Drive; token nunca em payload ou logs. Cliente ChatGPT primeiro.
**C. Roteamento concorrente:** acabar com inbox última linha; request_id + sessão + status + idempotência + TTL/lease; devolver resultado do MESMO request_id.
**D. Captura documental:** ligar a porta de upload Drive a credenciais escopadas; criar índice de PDFs, imagens, resumos e outputs (conferir hash/readback), modelo de aulas e relação entre arquivos. Resposta deve suportar preview/link conforme cliente.
**E. Steward/ledger:** emitir eventos de cada sessão, preservar histórico, aplicar revisões CAS em handoffs e índices com política de escrita e verificar. Conflito não sobrescreve.
**F. Start-Full automático:** formalizar política permanente de bootstrap no Start-Full/AGENTS/Registry e implementar E1–E11 por etapa, sem bloqueio desnecessário e sem tratar UNKNOWN como NEW.
**G. Multi-IA:** criar guia/manifest por Claude/Codex/Gemini/Copilot, teste real de dois clientes na mesma sessão/projeto, com consistência de eventos/artefatos.
**H. Recovery e restauração:** checkpoints por workspace com hashes/retention e R engine, verificar LATEST/índice/Drive readback e restauração de teste.

## INSTRUÇÕES DE RETOMADA PARA OUTRA IA
Ler este RFU e R14/R13, `LIFE/LEIA-PRIMEIRO.md`, Registry e Starts pertinentes. Inspecionar git `main`, workspace real no Drive e versão de migrações aplicada no PostgreSQL. Nunca declarar como implantado algo só testado localmente. A próxima etapa concreta é A+B+C+D integrada, usando as portas já implementadas. Não usar diretórios antigos `DocumentsDesktop/02-Life`; não tocar no fornecedor n8n.
