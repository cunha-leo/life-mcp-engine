# LIFE Recovery — Política canônica (R10)

## Decisão
O R é pacote cumulativo de **Recovery** e checkpoint de continuidade; NÃO é registro de cada palavra. Novo R ao fim de sessão substantiva, grande desenvolvimento, implantação, mudança arquitetural ou checkpoint aprovado; agentes podem sugerir quando o histórico crescer.

**Entrada:** `LIFE/00-Core/Starts/START-HERE-LIFE-RECOVERY.md`
**Pacotes:** `LIFE/00-Core/MemoryIA/Recovery`
**Drive:** https://drive.google.com/drive/folders/1KlNj8yn8l3nymlkivxAnhqshBZQJi0-N

Arquivamento dos Rs e ingestão estruturada no PostgreSQL são **duas operações independentes**. O ZIP imutável não substitui dados PostgreSQL; ingressar fontes no banco não substitui preservar originais. O Activity Ledger registra execução e provas.

`MemoryIA` é o destino canônico de históricos, sessões, exports e Recovery. `Knowledge/AI-Tooling` contém comandos, scripts e guias técnicos reutilizáveis — NÃO é o destino principal de sessões.

## Sucessão versionada
1. Empacotar contexto consolidado, versões anteriores integrais, código e estado comprovado.
2. Validar integridade ZIP/CRC, hashes SHA-256, diferenças e manifesto.
3. Publicar arquivo numerado imutável no Drive Recovery.
4. Atualizar `LIFE-MCP-LATEST.zip` e `RECOVERY-INDEX.md` somente após verificação.
5. Atualizar START HERE e, futuramente, enfileirar ingestão independente com evidências.
6. Não declarar `INGESTED` apenas porque existe ZIP no Drive.

## Ingestão
Fontes futuras: Rs, eventos/sessões CLI, exports de chats, arquivos de MemoryIA, checkpoints e documentos. Registrar origem, versão, hashes, seções, proveniência, tipo de conteúdo, vínculos, deduplicação idempotente e escopo por projeto. Não criar um único textão, nem tratar extração por headings como normalização semântica.
