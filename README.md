# LIFE MCP Engine

> **Engenharia de contexto, continuidade e governança para desenvolvimento com agentes de IA.**

**Python · Model Context Protocol (MCP) · n8n · PostgreSQL · Google Drive · Docker · Git**

O LIFE MCP Engine nasce de um problema prático: quando uma conversa termina, um agente muda ou uma ferramenta de IA é substituída, decisões, requisitos, evidências e contexto de um projeto podem se perder. A solução organiza esse conhecimento por workspace, permite recuperá-lo de forma rastreável e reduz a necessidade de reconstruir o contexto a cada interação.

O motor é independente; o LIFE é seu primeiro caso de aplicação e a UpexFlow utiliza essa infraestrutura nos seus projetos.

[Arquitetura](#arquitetura-operacional) · [Fluxo de trabalho](#fluxo-de-continuidade) · [Tecnologias](#tecnologias-e-ambientes) · [Evidências](#evidências-e-evolução) · [Limites](#segurança-e-limites)

## O que a solução entrega

| Capacidade | Benefício |
| --- | --- |
| Registro de workspaces e roteamento contextual | Identifica o projeto correto e evita misturar informações de áreas distintas. |
| Recoveries, versões e checkpoints | Preserva decisões e permite retomar atividades sem recomeçar do zero. |
| Catálogo e indexação de documentos | Localiza fontes e trechos relevantes de Markdown e DOCX. |
| Gateway via plugin n8n/MCP | Integra ferramentas de IA a uma central única de operações. |
| Fila transacional e correlação de solicitações | Reduz duplicidade e permite rastrear cada resposta. |
| Activity Ledger e evidências | Apoia auditoria, governança e acompanhamento da evolução. |

## Arquitetura operacional

```mermaid
flowchart TB
    A["ChatGPT / cliente autorizado"] --> P["Plugin n8n via MCP"]
    P --> Q["Data Table • fila de solicitações"]
    Q --> C["Central LIFE • n8n"]
    subgraph core["Camada de contexto e continuidade"]
      C --> R["Roteamento por workspace"]
      R --> G["Gateway de consulta"]
      G <--> DB[("PostgreSQL 17")]
      W["Workers Python • indexação e catálogo"] --> DB
    end
    D["Google Drive • fontes canônicas"] --> W
    D --- F["START • Recovery FULL • documentação"]
    DB --> O["Resposta com fonte, versão e correlação"]
    O --> C
    C --> A
    classDef primary fill:#0e7490,color:#fff,stroke:#155e75
    class C,G primary
```
A entrada operacional é o plugin n8n existente. O núcleo Python, os workers e o PostgreSQL apoiam a persistência e a recuperação; o Google Drive conserva os documentos canônicos. O endpoint MCP independente é uma implementação de outra etapa do projeto, não a porta operacional vigente documentada no M5.7.

## Fluxo de continuidade

```mermaid
flowchart LR
    A["Solicitar contexto"] --> B["Identificar workspace"]
    B --> C["Consultar índice"]
    C --> D["Localizar fonte e versão"]
    D --> E["Correlacionar resposta"]
    E --> F["Retomar trabalho"]
    F -. "Atualização controlada" .-> G["Checkpoint / Recovery"]
    G -. "Indexação" .-> C
```
O Registry organiza identidades e fontes. O START orienta a retomada rápida; o FULL concentra o contexto consolidado; os deltas registram mudanças posteriores. O Start-Full E1–E12 é um protocolo documentado e não equivale a uma homologação integral de sua execução automática.

## Tecnologias e ambientes

| Camada | Tecnologias e ferramentas |
| --- | --- |
| Motor e serviços | Python, SDK MCP, componentes HTTP/API |
| Orquestração | n8n, plugin MCP, workflows e Data Tables |
| Dados | PostgreSQL 17, SQL, migrations, catálogo e indexação lexical |
| Conhecimento | Google Drive, Markdown, DOCX, Recoveries |
| Infraestrutura | VPS Linux, Docker, EasyPanel, HTTPS e controle de acesso |
| Desenvolvimento | Git/GitHub, testes automatizados, checkpoints, documentação versionada |

## Evidências e evolução

Marcos históricos documentados (não são contagens em tempo real):

| Marco | Resultado |
| --- | --- |
| M2.1–M2.4 | Persistência PostgreSQL e ingestão de Recovery verificadas. |
| M3.9 | Indexação de conteúdo documental. |
| M4.2 | Central n8n e entrada única via plugin verificadas. |
| M5.4 • 25/11/2026 | Testes de concorrência e deduplicação: sete solicitações concluídas sem duplicidade no cenário testado. |
| M5.7 • 26/11/2026 | Consulta contextual por workspace com fonte, versão e hash; 31 workspaces, 486 revisões e 831 segmentos registrados no fechamento. |

A documentação M5.7 e os Recoveries posteriores ficam na fonte privada de continuidade. A branch padrão contém código e checkpoints de diferentes marcos; não deve ser interpretada como réplica integral do ambiente implantado.

## Explore o código

- [Núcleo Python](src/life_mcp/)
- [Migrações SQL](migrations/)
- [Checkpoints técnicos](docs/checkpoints/)
- [Decisões arquiteturais](docs/adr/)
- [Testes](tests/)

Para executar os testes locais, em ambiente Python preparado:

```powershell
py -m unittest discover -s tests -v
```

O servidor MCP de demonstração pode ser iniciado com o extra opcional MCP (`py -m pip install -e ".[mcp]"` e `py -m life_mcp.mcp_server`). O escopo depende da revisão de código utilizada; esse procedimento não reproduz a infraestrutura privada.

## Segurança e limites

- Acesso restrito a ferramentas e ambientes autorizados; dados privados e credenciais permanecem fora do Git.
- Identidade declarada de agente não substitui autenticação. A resposta deve corresponder ao identificador da solicitação.
- A busca documentada é lexical/textual; não anuncia embeddings, leitura automática do interior de ZIP/PDF ou sincronização universal de chats.
- Operações com alteração de estado exigem autorização apropriada. Acesso ao repositório não concede acesso à infraestrutura.

---

**Projeto de Leonardo Cunha** · Concepção, especificação, desenvolvimento assistido por IA, integração, validação e evolução.

[UpexFlow](https://upexflow.com/) · [LinkedIn](https://www.linkedin.com/in/cunha-leo/) · [GitHub](https://github.com/cunha-leo)

*Material de portfólio. O acesso ao repositório pode retornar ao modo privado; informações operacionais e dados pessoais não fazem parte da apresentação.*
