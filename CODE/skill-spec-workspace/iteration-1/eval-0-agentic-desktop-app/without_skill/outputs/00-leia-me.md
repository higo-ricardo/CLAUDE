# PropRadar — Arquitetura e Plano (v0)

App desktop (Python + Flet) para freelancers acompanharem **propostas comerciais**, com
**agentes de IA** que leem e-mails, reconstroem threads por cliente, resumem o histórico e
consolidam o estado de cada proposta. Tudo guardado em **banco local** (SQLite).

Este pacote fecha a arquitetura e o plano **antes** de escrever código. Leia na ordem:

| # | Arquivo | O que resolve |
|---|---------|---------------|
| 00 | `00-leia-me.md` | Escopo, premissas, glossário (este arquivo) |
| 01 | `01-arquitetura.md` | Componentes, camadas, fluxo de dados, modelo de execução, segurança |
| 02 | `02-modelo-de-dados.md` | Schema SQLite completo (DDL), índices, FTS5, migrações |
| 03 | `03-agentes-de-ia.md` | Abstração de provider, contratos das tarefas (JSON), prompts, cache, segurança de prompt |
| 04 | `04-plano-de-implementacao.md` | Fases, tarefas, critérios de aceite, primeiro commit |
| 05 | `05-decisoes-e-riscos.md` | ADRs, riscos, pontos em aberto com default recomendado |
| — | `transcript.md` | Como este material foi produzido e quais suposições foram feitas |

---

## 1. Resumo em um parágrafo

O PropRadar é um app **local-first** com quatro peças: (a) um **sincronizador de e-mail**
que baixa mensagens via IMAP de forma incremental e as organiza em threads; (b) um **banco
SQLite** que guarda clientes, threads, propostas, eventos e resultados dos agentes; (c) uma
**fila de jobs** processada em background que chama **agentes de IA** para classificar
mensagens, extrair fatos de propostas e resumir threads por cliente; e (d) uma **UI Flet**
com um "radar" (o que precisa de você hoje), lista de clientes, detalhe da proposta e busca.
A IA **propõe**, o humano **confirma** — nenhuma ação externa (enviar e-mail, mudar status)
é feita sem clique do usuário no v1.

## 2. Premissas assumidas

Como não houve perguntas de esclarecimento, o desenho assume:

1. **Um usuário, uma máquina**, Windows primeiro (ambiente atual), macOS/Linux depois.
2. **1 a 3 contas de e-mail** acessadas por **IMAP** (Gmail/Outlook via senha de app ou
   OAuth2). Ler e-mails e a pasta *Enviados* é essencial — a proposta "enviada" é do outbound.
3. Freelancer solo: dezenas de clientes, centenas a poucos milhares de threads.
4. **Local-first**: o banco nunca sai da máquina. LLM em nuvem é permitido para *texto*,
   com redação de PII e opção de usar **Ollama local** (modo privado).
5. UI em **português**; nomes de código em inglês.
6. Codinome do produto: **PropRadar** (pacote Python `propradar`).

Se alguma premissa acima estiver errada, ela muda principalmente 01 (§ segredos/OAuth) e 05.

## 3. Escopo

**Dentro (v1):** ingestão incremental de e-mail · threading RFC 5256 · extração e edição de
dados da proposta · resumo de thread por cliente · radar de follow-ups · busca full-text ·
timeline do cliente · export markdown/CSV · backup local · empacotamento desktop.

**Fora (v1):** enviar e-mail pelo app · responder automaticamente · sincronizar calendário ·
emitir nota fiscal/cobrança · multiusuário/equipe · mobile · plugin de navegador.

## 4. Glossário

- **Cliente (Client):** pessoa/empresa que contrata. Pode ter vários e-mails (`client_identities`).
- **Thread:** conversa reconstruída por `Message-ID`/`In-Reply-To`/`References` (+ fallback por assunto).
- **Proposta (Proposal):** o objeto de negócio. Aponta para um cliente e uma thread, tem valor,
  escopo, prazo, status e histórico de eventos.
- **Evento (ProposalEvent):** mudança de estado, envio, resposta, follow-up, nota manual.
- **Agente/Tarefa (Agent task):** unidade estreita e testável que chama o LLM (triage, extract, summarize).
- **Job:** execução persistida de uma tarefa, com estado, tentativas e erro.
- **Radar:** tela inicial com o que exige atenção (sem resposta há N dias, prazo próximo, pergunta aberta).

## 5. Decisões já tomadas (resumo — detalhe em 05)

- SQLite **WAL** + **FTS5**; um único escritor serializado.
- Migrações versionadas em SQL puro (`user_version`).
- Domínio em **Pydantic**; saída do LLM validada contra schema, nunca texto livre solto.
- Provider de LLM atrás de uma interface (`base.py`) — troca de modelo sem tocar no domínio.
- Credenciais no **keyring do SO**, nunca em arquivo de texto.
- IA só sugere; nada externo acontece sem confirmação humana.
