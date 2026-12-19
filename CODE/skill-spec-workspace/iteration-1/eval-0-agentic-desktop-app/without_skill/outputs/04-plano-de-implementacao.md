# 04 — Plano de implementação

Estimativas em "dias de dev focado" para um desenvolvedor. Ordem pensada para **reduzir
risco cedo** (spikes antes de comprometer a arquitetura) e ter algo usável por fase.

## Fase 0 — Spikes de risco (2–3 dias) — *fazer antes de qualquer estrutura*

Objetivo: provar o que pode inviabilizar o projeto.

- [ ] **S0.1 IMAP:** conectar em Gmail/Outlook (senha de app ou OAuth2), listar INBOX e
      *Enviados*, baixar 1 thread com `BODY.PEEK[]` sem marcar como lida. Guardar `UIDVALIDITY`/`UIDNEXT`.
- [ ] **S0.2 Flet:** janela com `NavigationRail` + uma tela; rodar um trabalho de background
      (`page.run_thread`) e atualizar a UI sem travar.
- [ ] **S0.3 LLM estruturado:** dada 1 thread `.eml`, obter JSON válido conforme o schema de
      `extract_proposal` (`json_schema` no provider de nuvem **e** `format:json` no Ollama).
- [ ] **S0.4 Empacotamento:** `flet build windows` (ou PyInstaller) gerando `.exe` que abre e
      grava em `%APPDATA%`. Descobrir agora os problemas de caminho em app congelado.

**Critério de saída:** os quatro spikes funcionam em ambiente real. Se S0.1 falhar para um
provider, decidir OAuth2 vs. app password antes da Fase 1.

## Fase 1 — Núcleo local (≈1 semana)

- [ ] `paths.py`, `config.py` (`config.toml`), `logging_setup.py`.
- [ ] `db/connection.py` (WAL, `busy_timeout`, conexão de escrita + pool de leitura),
      `migrate.py`, `migrations/0001_init.sql` (todo o schema de 02).
- [ ] Repositórios: `messages`, `clients`, `proposals`, `threads`, `jobs`.
- [ ] `domain/models.py` (Pydantic) + `domain/proposal_state.py` (máquina de estados + testes).
- [ ] `mail/imap_client.py`, `normalizer.py`, `threading.py` (RFC 5256 + fallback de assunto).
- [ ] `SyncService.sync_account()` one-shot (backfill 24 meses) com dedup por `raw_sha256`.
- [ ] UI: lista de mensagens/threads + detalhe simples; Config básica de conta.

**Aceite:** rodar "sincronizar" baixa e-mails reais, agrupa threads corretamente (validado com
fixtures de casos difíceis) e mostra na UI. `test_threading.py` verde.

## Fase 2 — Agentes e fila (≈1 semana)

- [ ] `jobs/queue.py` (tabela `jobs`, dedupe, prioridade, backoff) e `jobs/worker.py` (pool 1–3).
- [ ] `agents/providers/*` (base + ollama + openai_compat), `agents/schemas.py`,
      `agents/runner.py` (chama, valida, repara 1x, persiste em `agent_results`).
- [ ] Tarefas `triage`, `extract_proposal`, `summarize_thread` + `prompts/*.v1.md`.
- [ ] Cache por `input_hash`; debounce de summarize/extract por thread.
- [ ] UI: resumo da thread, sugestões de campo com badge de confiança + "confirmar/descartar".
- [ ] `agent_runs` + tela de Diagnóstico (últimos jobs, custo, reprocessar).

**Aceite:** ao chegar e-mail novo, jobs rodam sozinhos; thread ganha resumo; campos sugeridos
aparecem para confirmação; saída inválida do LLM não quebra nada (`test_agent_schemas.py`).

## Fase 3 — Domínio de propostas e Radar (≈1 semana)

- [ ] CRUD de proposta + detalhe (valor, escopo, prazo, status) com `proposal_events`.
- [ ] `domain/followups.py` + `followup_scan` job → `tasks`.
- [ ] Radar (home), tela de Cliente com timeline e rollup ("onde paramos").
- [ ] Busca FTS5 com filtros (cliente/status/período).
- [ ] Aplicação dos campos extraídos pelo agente (com histórico/auditoria).

**Aceite:** o freelancer abre o Radar e vê, de forma correta, o que precisa de ação; consegue
achar qualquer troca por busca e ver o histórico completo de uma proposta.

## Fase 4 — Polimento e entrega (≈1 semana)

- [ ] Segredos no **keyring**; App Lock opcional; modo privado (Ollama) como default amigável.
- [ ] Exports (markdown por cliente, CSV de propostas); backup `VACUUM INTO` com agendamento.
- [ ] Tratamento de erros de UX (sem internet, auth expirada, quota do LLM).
- [ ] Empacotamento final + ícone + versionamento + checagem de atualização (opcional).
- [ ] Documentação do usuário (5 páginas) e do desenvolvedor (como rodar/testar).

**Aceite:** instalar num PC limpo, configurar conta + provider, sincronizar e usar por um dia
real de trabalho sem intervenção técnica.

## Fase 5 — Evolução (backlog, sem prazo)

Draft reply (sugerido, nunca auto-enviado) · anexos PDF → escopo · rollup diário/semanal ·
embeddings locais para busca semântica · OAuth2 completo · macOS/Linux · notificações de SO ·
múltiplas contas com visão unificada.

---

## Ordem recomendada do primeiro commit

1. `pyproject.toml` (deps: `flet` **pinado**, `pydantic`, `httpx`, `keyring`, `platformdirs`;
   opcional `sqlcipher`). `src/propradar/__main__.py` abrindo uma janela vazia do Flet.
2. `paths.py` + `logging_setup.py` + `config.py`.
3. `db/connection.py` + `db/migrate.py` + `migrations/0001_init.sql`.
4. `domain/models.py` + `domain/proposal_state.py` + testes.
5. `mail/normalizer.py` + `mail/threading.py` + `tests/fixtures/eml/*` + testes.

Só depois de (1)–(5) verdes: IMAP, fila e agentes.

## Definição de pronto (DoD, vale para toda tarefa)

- Código na camada certa (dependências de 01 §2 respeitadas).
- Teste automatizado quando há regra (threading, state machine, validação de schema).
- Nenhuma chamada de rede/LLM na thread da UI.
- Erro tratado com mensagem ao usuário, nunca *crash* silencioso.
- `agent_runs` registrando custo/latência quando houver LLM.

## Riscos de cronograma

Fase 0 é a que mais pode estourar (IMAP/OAuth e empacotamento). Se S0.1 ou S0.4 atrasarem,
**não** avance para Fase 2–3: resolva antes, porque ambos contaminam todo o resto.
