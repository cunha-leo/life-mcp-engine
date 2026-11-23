# LIFE Launchpad — Contrato de entrada por sessão (R15 / M3.3)

Fontes: Recovery R15 FULL; R2 05-DECISOES-APROVADAS-R2, §§3.1–3.3; R9 ARQUITETURA-CONSOLIDADA.

## Comportamento
Launchpad é interface de sessão e NÃO Start-Full nem memória autônoma. Reapresentar painel não reinicia Project State ou E1–E11.
O cabeçalho traz resumo de 1–3 linhas apenas de Ledger/checkpoint verificado no workspace autorizado. Na ausência de evidência, dizer que o contexto não está verificado.
Ações rápidas: Onde paramos, Últimas atividades, Último Recovery, Start-Full, Escolher área, Contexto seletivo, Novo caminho, Reconciliar, Status e Automático.
Campo de mensagem livre deve continuar acessível sem seleção, formulário ou clique obrigatório. Palavra-chave e clique chamam a MESMA interpretação e mesma autorização.
O botão Último Recovery resolve o último pacote a partir do manifesto vigente, nunca assume permanentemente R15. Retomar usa Project State + checkpoint por projeto/branch.

## Segurança
UNKNOWN não é NEW. Completo não reexecuta assimilação. Interrompido recomeça da última etapa E verificada. Nenhuma intenção de texto autoriza escrita sem política e identificação atestada.
Não afirmar acesso a conversas privadas de outros hosts sem adaptador autenticado e origem auditável.

## Capacidades por host
Registrar supports_visual_ui, supports_session_open_hook, supports_conversation_read e supports_session_id por adaptador.
Quando o host não permitir evento de abertura antes da primeira mensagem, o fallback é a primeira ativação do LIFE na sessão, sem prometer painel automático em chat vazio.
As interfaces MCP Apps documentadas exibem widget depois da invocação; abertura automática incondicional depende da superfície ChatGPT e não pode ser forçada pelo servidor LIFE.

## Desenvolvimento comprovado nesta branch
Implementados contratos life.launchpad.view.v1 e life.launchpad.intent.v1. O parser lida com linguagem natural e botões sem gravar no Drive nem executar Start-Full.
Pendentes: adaptador/entrada real ChatGPT, correlação de request_id com o PostgreSQL, E1–E11 persistido, Ledger e checkpoint reais, homologação em nova conversa, regras de concorrência.
