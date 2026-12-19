# 01 — Arquitetura

## 1. Visão geral (diagrama lógico)

```
            ┌──────────────────────────── UI (Flet, thread principal) ───────────────────────────┐
            │  Radar │ Clientes │ Propostas │ Detalhe  │ Busca │ Config │ Diagnóstico            │
            └───────────────▲─────────────────────────────────────────────▲──────────────────┘
                            │ lê estado (consultas)                       │ dispara comandos
            ┌───────────────┴─────────────────────────────────────────────┴──────────────────┐
            │                      Services (casos de uso)                                    │
            │  SyncService · ProposalService · SummaryService · ExportService · SearchService  │
            └───────▲──────────────────────────────────┬─────────────────────────────────────┘
                    │                                  │ enfileira jobs
            ┌───────┴────────┐              ┌──────────▼─────────────────────────────────────┐
            │  Mail (IMAP)   │              │  Jobs: fila persistida + worker (thread pool)   │
            │  oauth, sync,  │              │  retry/backoff, idempotência, concorrência limitada
            │  threading     │              └──────────┬─────────────────────────────────────┘
            └───────▲────────┘                         │ executa tarefa
                    │                                  ▼
            ┌───────┴──────────────────────┐   ┌────────────────────────────────────────────┐
            │  Domain (Pydantic + regras)  │   │  Agents  → providers (OpenAI-compat /      │
            │  modelos, state machine,     │◄──│  Ollama / Anthropic) + schemas + prompts   │
            │  regras de follow-up         │   └────────────────────────────────────────────┘
            └───────▲──────────────────────┘
                    │ repositórios
            ┌───────┴──────────────────────────────────────────────────────────────────────┐
            │  SQLite (WAL) + FTS5  ·  arquivos: corpo bruto em disco, blobs de anexo      │
            └───────────────────────────────────────────────────────────────────────────────┘
```

## 2. Camadas e regras de dependência

Ordem: **UI → Services → (Domain | Mail | Jobs | Agents) → Repositories → SQLite**.
Nunca o contrário. A UI **não** conhece SQL, IMAP nem HTTP de LLM: só chama serviços e lê
*view models* prontos.

| Camada | Pacote | Responsabilidade | Pode depender de |
|--------|--------|------------------|------------------|
| UI | `ui/` | Telas, navegação, formatação | `services/` |
| Serviços | `services/` | Casos de uso, transações, orquestração | `domain/`, `db/`, `mail/`, `jobs/` |
| Domínio | `domain/` | Modelos, validação, state machine, regras | (nada de infra) |
| Mail | `mail/` | IMAP, OAuth, normalização, threading | `domain/` |
| Agentes | `agents/` | Providers + tarefas + validação de saída | `domain/` |
| Jobs | `jobs/` | Fila, worker, retry, agendamento | `db/`, `agents/` |
| Persistência | `db/` | Conexão, migrações, repositórios | SQLite |

## 3. Fluxo de dados (pipeline)

### 3.1 Ingestão de e-mail (incremental)

1. `SyncService.sync_account(account_id)` abre IMAP e lê, por pasta, `UIDVALIDITY` e `UIDNEXT`.
2. Se `UIDVALIDITY` mudou → **ressincronização completa** da pasta (marcar e refazer).
3. Backfill inicial: `SINCE` = hoje − janela configurável (default **24 meses**); busca
   `SINCE`, ou `UID <last_seen_uid+1>:*` nos ciclos seguintes.
4. Baixa **headers primeiro** (`ENVELOPE`, `BODYSTRUCTURE`) para criar as mensagens rápido;
   o **corpo** é baixado com `BODY.PEEK[]` (não marca como lido) em um segundo passe/lazy.
5. Cada mensagem é **normalizada** (`mail/normalizer.py`) para um `Message` do domínio e
   deduplicada por `raw_sha256` e por `message_id`.
6. **Threading** (`mail/threading.py`) reconstrói a conversa (RFC 5256) e associa/atualiza
   o cliente por remetente.
7. Ao detectar mensagem nova/alterada → enfileira jobs `triage`, `extract_proposal`,
   `summarize_thread` (com debounce por thread).
8. Pasta *Enviados* é sincronizada como as demais: mensagens com `from` = a própria conta
   contam como **outbound** (essencial para prazo de resposta/follow-up).

### 3.2 Tratamento por IA

```
mensagem nova → triage (por mensagem)  →  categoria, urgência, precisa_resposta?
             ↘ extract_proposal (por thread, debounced) → campos estruturados + confiança
             ↘ summarize_thread (por thread, debounced) → resumo + perguntas abertas + próximo passo
                          ↓
      ProposalService aplica sugestões (propostas de mudança, não automáticas)
                          ↓
      FollowupRules varrem propostas → geram itens no Radar
```

### 3.3 Feedback para a UI

A UI assina um **barramento de eventos in-process** (`ui/events.py`, ex.: filas/observers).
Quando um job termina, o serviço publica `MessageIngested`, `SummaryUpdated`,
`ProposalSuggestionReady`, `JobFailed`. A UI atualiza os componentes afetados. Nada de
polling agressivo; um *ticker* leve (2–5 s) atualiza contadores do Radar.

## 4. Modelo de execução (concorrência)

Três "mundos" de thread/async:

1. **Loop do Flet (principal):** só UI e handlers rápidos. Nunca bloqueie aqui.
2. **Worker de jobs (thread pool, 1–3 threads):** consome a fila persistida, chama IMAP/LLM.
   Trabalho síncrono (imaplib, httpx sync) roda aqui.
3. **Acesso ao banco:** biblioteca `sqlite3` é síncrona; com **WAL** permitimos vários leitores,
   mas **um único escritor**. Estratégia: conexão por thread (`check_same_thread=False` **não**
   é usado em cima de uma conexão compartilhada) e escritas serializadas por um `threading.Lock`
   ou por uma **thread escritora dedicada** com fila. Default: **uma conexão de escrita** (lock)
   + conexões de leitura por thread; `PRAGMA busy_timeout=5000`.

Chamadas longas da UI usam `page.run_thread(...)` / `asyncio.to_thread(...)`. Handlers de UI
que enfileiram trabalho retornam **imediatamente**.

**Idempotência:** cada job tem uma chave (`type` + `input_hash`); reprocessar a mesma entrada
devolve o resultado em `cache` (tabela `agent_results`) em vez de pagar o LLM de novo.

**Cancelamento/desligamento:** ao fechar o app, o worker drena a fila corrente, marca jobs
`running` como `pending` (para retomar) e fecha as conexões.

## 5. Sincronização e agendamento

- **Sync de e-mail:** manual (botão) + automático a cada `sync_interval_minutes` (default 15),
  com *cooldown* por conta e respeito a limites do servidor.
- **Follow-ups:** regra periódica (a cada hora) que varre propostas e materializa itens do Radar
  em `tasks`. Não dispara e-mail; só cria a pendência ("cobrar resposta de X").
- **Resumo diário:** opcional, gera um panorama de manhã (mensagens relevantes + prazos).

## 6. Armazenamento local

- **Banco:** `%APPDATA%/PropRadar/propradar.db` (SQLite, WAL).
- **Corpos brutos:** `data/mail/<account>/<message_id>.eml` (permite reprocessar com novo parser
  ou novo prompt sem rebaixar do servidor).
- **Anexos:** `data/attachments/<sha256>/<nome>`, referenciados por tabela (não baixados por
  default; baixados sob demanda).
- **Backup:** `VACUUM INTO 'backups/propradar-YYYYMMDD-HHMM.db'` — um comando, arquivo único.
- **Export:** markdown por cliente/proposta e CSV de propostas para planilha.

## 7. Segurança e privacidade

| Vetor | Medida |
|-------|--------|
| Credenciais | **keyring do SO** (`keyring.get_password("propradar/imap/<alias>", user)`); nada em config.txt |
| Transporte | IMAP sobre TLS; se OAuth, *refresh token* no keyring |
| Banco em repo compartilhado | opção **SQLCipher** (`pysqlcipher3`) com chave derivada do keyring/App Lock |
| PII para nuvem | **Redator** remove padrões (CPF, cartão, telefone, IBAN…) antes de enviar; modo `ollama` = zero nuvem |
| Prompt injection | corpo do e-mail entra **como dado delimitado**; instrução explícita para ignorar comandos no conteúdo; saída validada por schema; agentes **não têm tool de escrita/envio** |
| Rastreio | sem telemetria; logs locais redigidos; `agent_runs` para depurar custo/latência |
| Confirmação | mudanças de estado e envios só com clique do usuário (v1) |

## 8. Estrutura do projeto (proposta)

```
propradar/
├─ pyproject.toml
├─ README.md
├─ src/propradar/
│  ├─ __main__.py            # entrypoint: ft.run(main)
│  ├─ app.py                 # monta a UI, navegação, ciclo de vida
│  ├─ config.py              # load/save config.toml (sem segredos)
│  ├─ paths.py               # %APPDATA%, data/, backups/
│  ├─ logging_setup.py
│  ├─ db/
│  │  ├─ connection.py       # WAL, busy_timeout, conexão de escrita + leitura
│  │  ├─ migrate.py          # aplica migrations/, controla user_version
│  │  ├─ migrations/0001_init.sql, 0002_*.sql ...
│  │  └─ repositories/{messages,clients,proposals,jobs,agent_results,summaries,tasks}.py
│  ├─ domain/
│  │  ├─ models.py           # Pydantic: Client, Message, Thread, Proposal, Event...
│  │  ├─ proposal_state.py   # state machine + transições válidas
│  │  └─ followups.py        # regras → tasks
│  ├─ mail/
│  │  ├─ imap_client.py      # conexão, listagem, fetch PEEK, IDLE opcional
│  │  ├─ oauth.py            # fluxo OAuth2 (Gmail/Outlook)
│  │  ├─ normalizer.py       # raw → Message (parse de cabeçalho/corpo/encoding)
│  │  └─ threading.py        # RFC 5256 + fallback por assunto
│  ├─ agents/
│  │  ├─ providers/{base,openai_compat,ollama,anthropic}.py
│  │  ├─ schemas.py          # saída esperada de cada tarefa (Pydantic)
│  │  ├─ tasks/{triage,extract_proposal,summarize_thread}.py
│  │  ├─ prompts/*.v1.md
│  │  └─ runner.py           # chama provider, valida, persiste, publica evento
│  ├─ jobs/{queue,worker,scheduler}.py
│  ├─ services/{sync,proposal,summary,search,export,diagnostics}_service.py
│  └─ ui/
│     ├─ router.py, events.py
│     ├─ views/{radar,clients,client_detail,proposal_detail,search,settings,diagnostics}.py
│     └─ components/{proposal_card,timeline,status_chip,confidence_badge,chat_thread}.py
├─ tests/
│  ├─ fixtures/eml/*.eml      # threads de exemplo (inclui casos difíceis)
│  ├─ test_threading.py test_normalizer.py test_state_machine.py
│  └─ test_agent_schemas.py   # saída inválida do LLM → rejeitada/retentada
└─ scripts/{dev_run.ps1, package.ps1, backup.ps1}
```

## 9. UI (telas e navegação)

- **Radar (home):** cartões do que exige ação — "sem resposta há N dias", "prazo em X dias",
  "pergunta aberta do cliente", "sugestão de status pendente de confirmação". É a tela que
  o freelancer abre de manhã.
- **Clientes:** lista com status agregado (nº de propostas, valor em jogo, última interação).
- **Cliente (detalhe):** cabeçalho + **timeline** de threads/propostas + resumo IA do histórico
  ("onde paramos com este cliente").
- **Proposta (detalhe):** campos editáveis (valor, escopo, prazo, status), eventos, e-mails
  vinculados, resumo da thread e "próximo passo sugerido".
- **Busca:** FTS5 sobre assunto+corpo, filtros por cliente/status/período.
- **Config:** contas, provider de LLM (nuvem/Ollama), janela de backfill, intervalos, privacidade.
- **Diagnóstico:** últimos jobs, falhas, custo/latência por modelo, botão "reprocessar thread".

Flet: navegação por `NavigationRail`/`NavigationBar`; telas em `Views` trocadas pelo router;
estado imutável em *view models*; componentes reutilizáveis para cartões/chips. **Fixar a
versão do Flet** no `pyproject.toml` (a API muda entre versões, ex.: `ft.app` ↔ `ft.run`) e
testar o empacotamento cedo (fase 0).

## 10. Tratamento de erros e observabilidade

- **Fila:** `pending → running → done | failed(retry com backoff) | dead(após N tentativas)`.
  Erros classificados: `transient` (rede/IMAP/429) → retry; `permanent` (schema inválido, auth)
  → `failed` visível no Diagnóstico.
- **LLM:** saída inválida → 1 retry com "repair prompt"; ainda inválido → registra e segue
  (a UI mostra "sugestão indisponível", nunca quebra a tela).
- **Logs:** `logs/propradar.log` rotativo, com redação de PII.
- **Diagnóstico:** painel com últimas execuções, tokens, custo estimado e reprocessar.

## 11. Empacotamento

`flet build windows` (ou PyInstaller) gerando `.exe`; dados em `%APPDATA%`. Atualização
opcional checando releases do GitHub (baixa e troca o binário). Testar desde a fase 0 para
não descobrir problemas de *frozen app* (caminhos, `sys._MEIPASS`) no fim.
