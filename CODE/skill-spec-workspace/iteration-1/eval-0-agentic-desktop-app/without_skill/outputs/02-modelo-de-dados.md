# 02 — Modelo de dados (SQLite)

Local: `%APPDATA%/PropRadar/propradar.db`. Config: **WAL**, `foreign_keys=ON`,
`busy_timeout=5000`, `synchronous=NORMAL`. Migrações aplicadas em ordem por
`db/migrate.py` usando `PRAGMA user_version`.

Convenções: `id INTEGER PRIMARY KEY` (rowid), timestamps em **UTC ISO-8601** (`TEXT`),
dinheiro em **centavos** (`INTEGER`) com moeda ISO (`TEXT`), JSON em `TEXT` validado na camada
de domínio.

## 1. Contas e pastas

```sql
CREATE TABLE accounts (
  id            INTEGER PRIMARY KEY,
  alias         TEXT NOT NULL UNIQUE,        -- "gmail-pessoal"
  email_address TEXT NOT NULL,
  display_name  TEXT,
  provider      TEXT NOT NULL,               -- gmail | outlook | generic
  auth_kind     TEXT NOT NULL,               -- app_password | oauth2
  imap_host     TEXT NOT NULL,
  imap_port     INTEGER NOT NULL DEFAULT 993,
  keyring_ref   TEXT NOT NULL,               -- chave no keyring do SO
  sent_mailbox  TEXT DEFAULT 'Sent',         -- pasta com outbound
  enabled       INTEGER NOT NULL DEFAULT 1,
  created_at    TEXT NOT NULL
);

CREATE TABLE mailboxes (
  id           INTEGER PRIMARY KEY,
  account_id   INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  name         TEXT NOT NULL,                -- INBOX, Sent, ...
  uidvalidity  INTEGER,
  uidnext      INTEGER,
  last_seen_uid INTEGER DEFAULT 0,
  last_sync_at TEXT,
  role         TEXT,                         -- inbox | sent | archive | other
  UNIQUE(account_id, name)
);
```

## 2. Mensagens e threads

```sql
CREATE TABLE messages (
  id             INTEGER PRIMARY KEY,
  account_id     INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  mailbox_id     INTEGER NOT NULL REFERENCES mailboxes(id) ON DELETE CASCADE,
  uid            INTEGER NOT NULL,
  message_id     TEXT,                        -- cabeçalho Message-ID
  in_reply_to    TEXT,                        -- header In-Reply-To
  refs           TEXT,                        -- header References (lista serializada)
  subject        TEXT,
  subject_norm   TEXT,                        -- sem Re:/Fwd:, minúsculo
  from_addr      TEXT,
  from_name      TEXT,
  to_addrs       TEXT,                        -- JSON array
  cc_addrs       TEXT,                        -- JSON array
  date_utc       TEXT,                        -- ISO-8601
  is_outbound    INTEGER NOT NULL DEFAULT 0,  -- from == conta
  has_attachments INTEGER NOT NULL DEFAULT 0,
  body_text      TEXT,                        -- texto extraído (pode ser NULL se só HTML)
  raw_path       TEXT,                        -- caminho do .eml no disco
  raw_sha256     TEXT NOT NULL,               -- dedup + idempotência
  thread_id      INTEGER REFERENCES threads(id) ON DELETE SET NULL,
  client_id      INTEGER REFERENCES clients(id) ON DELETE SET NULL,
  ingested_at    TEXT NOT NULL,
  UNIQUE(account_id, mailbox_id, uid),
  UNIQUE(raw_sha256)
);
CREATE INDEX idx_msg_thread  ON messages(thread_id, date_utc);
CREATE INDEX idx_msg_client  ON messages(client_id, date_utc DESC);
CREATE INDEX idx_msg_msgnid  ON messages(message_id);
CREATE INDEX idx_msg_from    ON messages(from_addr);

CREATE TABLE threads (
  id            INTEGER PRIMARY KEY,
  account_id    INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  thread_key    TEXT NOT NULL,               -- root Message-ID ou chave de fallback
  subject_norm  TEXT,
  client_id     INTEGER REFERENCES clients(id) ON DELETE SET NULL,
  first_date    TEXT,
  last_date     TEXT,                        -- último in/out (para follow-up)
  last_inbound_at TEXT,
  last_outbound_at TEXT,
  message_count INTEGER NOT NULL DEFAULT 0,
  needs_attention INTEGER NOT NULL DEFAULT 0,
  UNIQUE(account_id, thread_key)
);
CREATE INDEX idx_thread_client ON threads(client_id, last_date DESC);
```

## 3. Clientes

```sql
CREATE TABLE clients (
  id          INTEGER PRIMARY KEY,
  name        TEXT NOT NULL,
  company     TEXT,
  status      TEXT NOT NULL DEFAULT 'active',  -- active | dormant | archived
  notes_md    TEXT,
  created_at  TEXT NOT NULL
);

CREATE TABLE client_identities (          -- um cliente pode ter vários e-mails
  id           INTEGER PRIMARY KEY,
  client_id    INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  email        TEXT NOT NULL,
  display_name TEXT,
  UNIQUE(email)
);
CREATE INDEX idx_identity_client ON client_identities(client_id);
```

## 4. Propostas e eventos

```sql
CREATE TABLE proposals (
  id             INTEGER PRIMARY KEY,
  client_id      INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  thread_id      INTEGER REFERENCES threads(id) ON DELETE SET NULL,
  title          TEXT NOT NULL,
  scope_md       TEXT,
  amount_cents   INTEGER,
  currency       TEXT DEFAULT 'BRL',
  status         TEXT NOT NULL DEFAULT 'draft',
     -- draft | sent | awaiting_reply | negotiating | accepted | declined | expired | parked
  sent_at        TEXT,
  expires_at     TEXT,                       -- validade da proposta
  next_action    TEXT,                       -- texto do próximo passo
  next_action_at TEXT,                       -- quando cobrar / prazo
  source         TEXT NOT NULL DEFAULT 'manual',  -- manual | agent
  confidence     REAL,                       -- 0..1 quando sugerida por agente
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL
);
CREATE INDEX idx_prop_status ON proposals(status, next_action_at);
CREATE INDEX idx_prop_client ON proposals(client_id, updated_at DESC);

CREATE TABLE proposal_events (
  id           INTEGER PRIMARY KEY,
  proposal_id  INTEGER NOT NULL REFERENCES proposals(id) ON DELETE CASCADE,
  type         TEXT NOT NULL,                -- created|status_change|sent|reply|followup|note
  occurred_at  TEXT NOT NULL,
  from_status  TEXT,
  to_status    TEXT,
  message_id   INTEGER REFERENCES messages(id) ON DELETE SET NULL,
  payload_json TEXT,
  actor        TEXT NOT NULL DEFAULT 'user'  -- user | agent
);
CREATE INDEX idx_evt_prop ON proposal_events(proposal_id, occurred_at);
```

## 5. Resultados dos agentes (cache + auditoria)

```sql
CREATE TABLE agent_results (
  id             INTEGER PRIMARY KEY,
  task           TEXT NOT NULL,              -- triage | extract_proposal | summarize_thread
  scope_type     TEXT NOT NULL,              -- message | thread | proposal
  scope_id       INTEGER NOT NULL,
  input_hash     TEXT NOT NULL,              -- sha256(conteúdo relevante)
  provider       TEXT NOT NULL,
  model          TEXT NOT NULL,
  prompt_version TEXT NOT NULL,
  output_json    TEXT NOT NULL,              -- validado contra schema
  confidence     REAL,
  created_at     TEXT NOT NULL,
  UNIQUE(task, scope_type, scope_id, input_hash, provider, model, prompt_version)
);

CREATE TABLE summaries (                     -- visão "renderizada" por thread/cliente
  id            INTEGER PRIMARY KEY,
  thread_id     INTEGER REFERENCES threads(id) ON DELETE CASCADE,
  client_id     INTEGER REFERENCES clients(id) ON DELETE CASCADE,
  kind          TEXT NOT NULL,               -- thread | client_rollup | daily
  content_md    TEXT NOT NULL,
  input_hash    TEXT NOT NULL,
  model         TEXT NOT NULL,
  prompt_version TEXT NOT NULL,
  created_at    TEXT NOT NULL
);
CREATE INDEX idx_sum_thread ON summaries(thread_id, created_at DESC);
CREATE INDEX idx_sum_client ON summaries(client_id, kind, created_at DESC);
```

## 6. Fila de jobs, execuções e tarefas do radar

```sql
CREATE TABLE jobs (
  id           INTEGER PRIMARY KEY,
  type         TEXT NOT NULL,                -- sync_mail | triage | extract | summarize | rollup | followup_scan
  payload_json TEXT NOT NULL,
  dedupe_key   TEXT,                          -- evita duplicar job igual
  state        TEXT NOT NULL DEFAULT 'pending', -- pending|running|done|failed|dead
  priority     INTEGER NOT NULL DEFAULT 100,
  attempts     INTEGER NOT NULL DEFAULT 0,
  max_attempts INTEGER NOT NULL DEFAULT 3,
  run_after    TEXT,                          -- agendamento/backoff
  last_error   TEXT,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  UNIQUE(dedupe_key, state)                   -- pendente duplicado não entra
);
CREATE INDEX idx_jobs_state ON jobs(state, priority, run_after);

CREATE TABLE agent_runs (                     -- telemetria de custo/latência
  id           INTEGER PRIMARY KEY,
  job_id       INTEGER REFERENCES jobs(id) ON DELETE SET NULL,
  provider     TEXT, model TEXT,
  tokens_in    INTEGER, tokens_out INTEGER,
  cost_estimate REAL, latency_ms INTEGER,
  ok           INTEGER, error TEXT,
  created_at   TEXT NOT NULL
);

CREATE TABLE tasks (                          -- itens do Radar (follow-ups, prazos)
  id           INTEGER PRIMARY KEY,
  kind         TEXT NOT NULL,                 -- follow_up | deadline | open_question | confirm_status
  proposal_id  INTEGER REFERENCES proposals(id) ON DELETE CASCADE,
  client_id    INTEGER REFERENCES clients(id) ON DELETE CASCADE,
  title        TEXT NOT NULL,
  due_at       TEXT,
  state        TEXT NOT NULL DEFAULT 'open',  -- open | done | snoozed | dismissed
  snooze_until TEXT,
  created_at   TEXT NOT NULL
);
CREATE INDEX idx_tasks_state ON tasks(state, due_at);
```

## 7. Busca full-text (FTS5)

```sql
CREATE VIRTUAL TABLE messages_fts USING fts5(
  subject, body_text, from_addr,
  content='messages', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);

-- manter em sincronia com triggers
CREATE TRIGGER messages_ai AFTER INSERT ON messages BEGIN
  INSERT INTO messages_fts(rowid, subject, body_text, from_addr)
  VALUES (new.id, new.subject, new.body_text, new.from_addr);
END;
CREATE TRIGGER messages_ad AFTER DELETE ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, subject, body_text, from_addr)
  VALUES('delete', old.id, old.subject, old.body_text, old.from_addr);
END;
CREATE TRIGGER messages_au AFTER UPDATE ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, subject, body_text, from_addr)
  VALUES('delete', old.id, old.subject, old.body_text, old.from_addr);
  INSERT INTO messages_fts(rowid, subject, body_text, from_addr)
  VALUES (new.id, new.subject, new.body_text, new.from_addr);
END;
```

> Busca: `SELECT ... FROM messages_fts JOIN messages m ON m.id = messages_fts.rowid
> WHERE messages_fts MATCH ? ORDER BY m.date_utc DESC LIMIT 50;`

## 8. Config (não sensível) e agendamento

```sql
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL);
-- exemplos: llm.provider=ollama, llm.model=llama3.1:8b, privacy.redact_pii=1,
--           sync.interval_minutes=15, sync.backfill_months=24, followup.no_reply_days=5
```

## 9. Consultas-chave que a UI usa

- **Radar — sem resposta:** propostas com `status='sent'` e `threads.last_outbound_at` mais
  antigo que `now - no_reply_days` e `last_inbound_at` anterior ao envio:
  ```sql
  SELECT p.*, t.last_outbound_at FROM proposals p
  JOIN threads t ON t.id = p.thread_id
  WHERE p.status IN ('sent','awaiting_reply','negotiating')
    AND t.last_outbound_at > COALESCE(t.last_inbound_at,'')
    AND julianday('now') - julianday(t.last_outbound_at) > :no_reply_days;
  ```
- **Prazo próximo:** `WHERE next_action_at <= date('now','+7 day') AND status NOT IN
  ('accepted','declined','expired')`.
- **Rollup do cliente:** última linha de `summaries` por `client_id` com `kind='client_rollup'`.

## 10. Regras de integridade

- `messages.thread_id` e `client_id` são **derivados** (preenchidos pelo pipeline) — nunca
  digitados na UI.
- Apagar conta/cliente propaga em cascata; o `.eml` em disco é removido por um *janitor*.
- Toda mudança de `proposals.status` gera uma linha em `proposal_events`.
- `agent_results` é **append-only** e serve de cache: mesma `input_hash` + modelo + prompt →
  reaproveita.
