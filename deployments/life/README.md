# LIFE — Operação e recuperação (M3.8, 23/11/2026)

## Serviços em execução

A Central n8n permanece **um workflow**, ID `5D3heJuEuFNM8iLh`. As duas unidades abaixo são serviços administrativos de backend, não novos workflows n8n:

- `life-recovery-worker.timer`: a cada hora, procura candidatos na fila M3.7. Para novos Recoveries, exige registro de release no manifesto oficial, SHA-256 do ZIP e de cada arquivo, sucessão válida e importação transacional com readback.
- `life-offsite-backup.timer`: diariamente às 05:00 UTC com tolerância de até dez minutos, gera `pg_dump -Fc`, cifra os bytes via `rclone crypt`, descarrega e restaura uma cópia em banco isolado, e prepara um arquivo TAR de conteúdo cifrado.

O Windows executa a tarefa `LIFE-Offsite-OneDrive-Sync` às 04:30 no horário local e no login, levando os TAR cifrados ao `OneDrive/Documentos/LIFE-Offsite-Backups` por SSH/SCP com SHA-256.

**Atenção:** a tarefa Windows depende do equipamento ligado e da sessão disponível. A confirmação do hash é da cópia na pasta local sincronizada do OneDrive; a conclusão da sincronização pela nuvem Microsoft precisa de verificação independente. A chave do `rclone crypt` está na configuração protegida da VPS; **falta uma cópia de recuperação da chave fora da VPS**, sob controle do proprietário. Sem ela, uma perda total da VPS pode tornar as cópias cifradas irrecuperáveis. Não publicar ou versionar segredos neste repositório.

## Verificações rápidas

```bash
systemctl list-timers --all life-offsite-backup.timer life-recovery-worker.timer
systemctl status life-recovery-worker.service
journalctl -u life-recovery-worker.service -n 40 --no-pager
journalctl -u life-offsite-backup.service -n 40 --no-pager
cat /var/log/life-mcp-offsite/last-success
```

A fila `life.recovery_ingest_candidates` usa estados `DISCOVERED`, `VERIFYING`, `VERIFIED`, `INGESTING`, `VALIDATED`, `RETRY`, `QUARANTINED` e `ALREADY_CATALOGED`. A Central possui a operação `fila_recovery`. Uma linha `DISCOVERED` **não significa conteúdo importado**.

## Recuperação do banco

O arquivo `LIFE-DB-ENCRYPTED-AAAA...`.tar contém somente conteúdo cifrado, com SHA-256 ao lado. Após obter uma configuração legítima de `rclone crypt` compatível e recuperar o TAR do armazenamento externo:

1. Conferir SHA-256 do TAR antes de extraí-lo num diretório restrito.
2. Extrair conteúdo cifrado, sem assumir que o nome físico corresponde ao original.
3. Descriptografar para `life_mcp_db.dump` utilizando o remote `crypt` correto.
4. Conferir hash do dump com `last-success`, quando disponível.
5. Restaurar primeiro em **novo banco** com `pg_restore --exit-on-error`, validar `life.recovery_packages`, tabelas de continuidade, checksums e permissões.
6. Só depois planejar recuperação de produção, preservando bancos existentes e exigindo autorização.

O ensaio de 23/11/2026 recuperou da pasta OneDrive no Windows um TAR cifrado (7.700.480 bytes), devolveu-o à VPS e restaurou seis pacotes Recovery no PostgreSQL isolado.

## Limites e dependências

- O remote Google Drive usado na VPS (`upexnote-drive:`) **lê**, mas sua credencial atual não permite escrita (HTTP 403); por isso não é destino de backup. O cliente OAuth partilhado do rclone informou descontinuação durante 2026; necessita cliente OAuth próprio e nova autorização para confiabilidade futura.
- O importador de Recoveries usa este remote apenas para **leitura** de ZIPs oficiais e do manifesto. Não executa scripts incluídos nos ZIPs.
- OID Connect de `authai.upexflow.com` ainda não fornece metadados de discovery (HTTP 404). Não habilitar acesso a workspaces privados no MCP sem autenticação e isolamento por usuário.
- Indexação integral de DOCX, conteúdo dos cursos e execução real de Start-Full E1–E12 não fazem parte do importador de ZIP Recovery e requerem contratos separados.
