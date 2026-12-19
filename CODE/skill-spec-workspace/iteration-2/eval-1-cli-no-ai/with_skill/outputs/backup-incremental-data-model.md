# Modelagem de Dados — bkinc

Autoexecutável: quem implementa lendo só este arquivo cria o catálogo e as
migrations. Armazenamento escolhido: **SQLite** (stdlib `sqlite3`), um único
arquivo `<destino>/.bkinc/catalog.db`, em **layout relacional levemente
normalizado** — o suficiente para responder "o que mudou desde o último run?"
por query indexada, sem carregar o índice inteiro em memória.

Decisões que amarram este arquivo (ver `<slug>-spec.md`):
- **ADR-11** — SQLite, não JSON; `journal_mode=DELETE` (não WAL) porque o
  destino é um HD removível que pode ser ejetado com o banco aberto.
- **ADR-12** — os **dados** moram em `<destino>/data/<source_id>/<rel_path>`
  (layout espelhado). O banco guarda **metadados**, não bytes de arquivo.
- **ADR-13** — `size` + `mtime_ns` são a chave primária da detecção de mudança;
  `content_hash` é preenchido só quando `--verify-hash` (ou reaproveitado).
- **RN-08** — `source_id` = `blake2b(caminho canônico + hostname)[0:16]`.

Convenções: timestamps são **inteiros em nanossegundos desde a época UTC**
(`*_ns`, para não perder precisão de mtime e evitar ambiguidade de fuso);
textos de caminho são armazenados em forma **canônica relativa** à origem, com
`/` como separador (normalizado), e a codificação usada na leitura é
`surrogateescape` (Windows com nomes fora de UTF-8).

---

## Entidades/Schemas

```python
# 1) meta — metadados do catálogo (versão de schema, identidade do destino)
class Meta(BaseModel):
    key: str                      # PK; ex.: "schema_version", "tool_version",
                                  # "destination_path", "created_at_ns", "hostname"
    value: str                    # sempre texto; quem lê converte
    updated_at_ns: int


# 2) sources — uma linha por origem monitorada neste destino
class Source(BaseModel):
    id: str                       # PK; blake2b(origem canônica + hostname)[0:16]
    canonical_path: str           # caminho absoluto canônico na última vez visto
    last_seen_path: str           # como o usuário passou (para mensagens)
    label: str | None = None      # nome amigável opcional (ex.: "Fotos")
    created_at_ns: int
    last_run_id: str | None = None    # FK lógica → runs.id (última run desta origem)


# 3) runs — histórico de execuções (log de execuções do RF-16)
class Run(BaseModel):
    id: str                       # PK; hex aleatório de 16 bytes (uuid4().hex[:16])
    source_id: str                # FK lógica → sources.id  (uma run por origem)
    tool_version: str
    started_at_ns: int
    finished_at_ns: int | None = None
    # 'running' | 'ok' | 'partial' | 'interrupted' | 'error'  (RN-07)
    status: str = "running"
    dry_run: bool = False
    delete_enabled: bool = False
    verify_hash: bool = False
    scanned: int = 0
    copied: int = 0
    skipped: int = 0
    deleted: int = 0
    failed: int = 0
    bytes_copied: int = 0
    exit_code: int | None = None


# 4) files — estado ATUAL de cada arquivo por origem (o índice da incrementalidade)
#    Chave composta (source_id, rel_path). Não versiona histórico de conteúdo.
class FileEntry(BaseModel):
    source_id: str                # PK parcial; FK lógica → sources.id
    rel_path: str                 # PK parcial; caminho canônico relativo à origem
    kind: str                     # 'file' | 'dir' | 'symlink' | 'special'
    size: int | None = None       # bytes; None para dir/symlink
    mtime_ns: int | None = None   # mtime da ORIGEM na última observação (RN-10)
    content_hash: str | None = None   # blake2b hex; só com --verify-hash ou herdado
    blob_path: str | None = None  # caminho relativo sob <destino>/data/ (None p/ dir)
    mode: int | None = None       # bits de permissão POSIX quando o FS permite
    symlink_target: str | None = None  # alvo textual quando kind='symlink' (RN-11)
    # 'present' | 'deleted'        (RN-06: 'deleted' só vira remoção física com --delete)
    state: str = "present"
    first_seen_run_id: str
    last_seen_run_id: str


# 5) changes — o que aconteceu com cada caminho em cada run (auditoria / --verbose)
class Change(BaseModel):
    run_id: str                   # PK parcial; FK lógica → runs.id
    rel_path: str                 # PK parcial
    # 'added' | 'modified' | 'deleted' | 'skipped' | 'failed' | 'skipped_changing'
    change_type: str
    bytes: int = 0
    error: str | None = None      # motivo quando change_type='failed'
    at_ns: int
```

> Os "Modelos" acima são as *dataclasses* do núcleo (`bkinc/core/models.py`,
> ver `<slug>-code-model.md`); as tabelas SQLite são o mapeamento direto delas.
> Não há ORM — `sqlite3` cru com SQL explícito, o que mantém zero dependências
> (ADR-4).

### DDL de referência (fonte única — o código deve bater com isto)

```sql
PRAGMA journal_mode = DELETE;      -- HD removível: sem -wal/-shm órfãos (ADR-11)
PRAGMA foreign_keys = ON;
PRAGMA synchronous = FULL;         -- integridade > vel. num catálogo pequeno

CREATE TABLE meta (
    key           TEXT PRIMARY KEY,
    value         TEXT NOT NULL,
    updated_at_ns INTEGER NOT NULL
) WITHOUT ROWID;

CREATE TABLE sources (
    id                TEXT PRIMARY KEY,
    canonical_path    TEXT NOT NULL UNIQUE,
    last_seen_path    TEXT NOT NULL,
    label             TEXT,
    created_at_ns     INTEGER NOT NULL,
    last_run_id       TEXT REFERENCES runs(id)   -- circular: criado depois via ALTER? ver nota
) WITHOUT ROWID;

CREATE TABLE runs (
    id             TEXT PRIMARY KEY,
    source_id      TEXT NOT NULL REFERENCES sources(id),
    tool_version   TEXT NOT NULL,
    started_at_ns  INTEGER NOT NULL,
    finished_at_ns INTEGER,
    status         TEXT NOT NULL CHECK (status IN
                     ('running','ok','partial','interrupted','error')),
    dry_run        INTEGER NOT NULL DEFAULT 0,
    delete_enabled INTEGER NOT NULL DEFAULT 0,
    verify_hash    INTEGER NOT NULL DEFAULT 0,
    scanned        INTEGER NOT NULL DEFAULT 0,
    copied         INTEGER NOT NULL DEFAULT 0,
    skipped        INTEGER NOT NULL DEFAULT 0,
    deleted        INTEGER NOT NULL DEFAULT 0,
    failed         INTEGER NOT NULL DEFAULT 0,
    bytes_copied   INTEGER NOT NULL DEFAULT 0,
    exit_code      INTEGER
);
CREATE INDEX idx_runs_source_started ON runs(source_id, started_at_ns DESC);

CREATE TABLE files (
    source_id         TEXT NOT NULL REFERENCES sources(id),
    rel_path          TEXT NOT NULL,
    kind              TEXT NOT NULL CHECK (kind IN ('file','dir','symlink','special')),
    size              INTEGER,
    mtime_ns          INTEGER,
    content_hash      TEXT,
    blob_path         TEXT,
    mode              INTEGER,
    symlink_target    TEXT,
    state             TEXT NOT NULL DEFAULT 'present'
                        CHECK (state IN ('present','deleted')),
    first_seen_run_id TEXT NOT NULL,
    last_seen_run_id  TEXT NOT NULL,
    PRIMARY KEY (source_id, rel_path)
) WITHOUT ROWID;
CREATE INDEX idx_files_state ON files(source_id, state);
CREATE INDEX idx_files_hash  ON files(content_hash) WHERE content_hash IS NOT NULL;

CREATE TABLE changes (
    run_id      TEXT NOT NULL REFERENCES runs(id),
    rel_path    TEXT NOT NULL,
    change_type TEXT NOT NULL CHECK (change_type IN
                  ('added','modified','deleted','skipped','failed','skipped_changing')),
    bytes       INTEGER NOT NULL DEFAULT 0,
    error       TEXT,
    at_ns       INTEGER NOT NULL,
    PRIMARY KEY (run_id, rel_path)
) WITHOUT ROWID;
CREATE INDEX idx_changes_type ON changes(run_id, change_type);
```

> **Nota sobre a FK circular `sources.last_run_id → runs.id` e
> `runs.source_id → sources.id`:** SQLite aceita criar as tabelas na ordem
> `sources`→`runs` com `FOREIGN KEYS` desabilitado durante o DDL (o `PRAGMA`
> de FK vale por conexão; o DDL roda em conexão sem FK, os acessos em conexão
> com FK). Alternativa mais simples, se preferir evitar a circularidade: **não
> declare** `sources.last_run_id` como FK — trate-a como referência lógica e
> deixe `runs` como dona da relação. Recomenda-se esta segunda opção na v1.

---

## Relações

| Entidade A | Relação | Entidade B | Regra |
|---|---|---|---|
| `Source` | 1:N | `Run` | Uma origem tem muitas execuções. `runs.source_id` obrigatório. Apagar origem **não** apaga histórico na v1 (sem `ON DELETE CASCADE`). |
| `Source` | 1:N | `FileEntry` | PK composta `(source_id, rel_path)` garante unicidade do caminho por origem (RN-09). |
| `Run` | 1:N | `Change` | Cada run registra suas mudanças; `changes` apagado só por manutenção de histórico (`prune`, v2). |
| `Run` | 1:N | `FileEntry` | Relação lógica via `first_seen_run_id` / `last_seen_run_id` (não FK, para não bloquear deleção de run antiga). |
| `Source` | 1:1 | `Source` (destino) | `canonical_path` é `UNIQUE`: dois `source_id` não podem apontar para o mesmo caminho (evita duplicata por caminho equivalente, RF-17). |
| `FileEntry` | 1:1 | arquivo em `data/` | `blob_path` aponta para o arquivo físico; a existência do blob é verificada por `verify`, não por FK (o FS não é o banco). |
| `Meta` | 1:1 | catálogo | `schema_version` governa migração (ver abaixo). |

Integridade referencial: `PRAGMA foreign_keys = ON` em toda conexão de escrita;
`runs.source_id` e `changes.run_id` são `NOT NULL` com FK declarada;
`files.source_id` idem.

---

## Migrations

Estratégia: **versionamento por `meta.schema_version`** (inteiro), com
migrações *forward-only* aplicadas em transação única, **nunca silenciosas**
(NFR Compatibilidade de dados).

- `meta.schema_version` é gravado na criação (`init`) com o valor da constante
  `SCHEMA_VERSION` do código.
- Ao abrir o catálogo, o `SqliteCatalog` compara:
  - `db_version == SCHEMA_VERSION` → abre normalmente.
  - `db_version < SCHEMA_VERSION` → roda a cadeia de migrações registradas
    (`MIGRATIONS: dict[int, Callable[[Connection], None]]`, de `v` para `v+1`),
    dentro de uma transação; grava a nova versão; loga "schema migrado v→v+1".
  - `db_version > SCHEMA_VERSION` → **aborta** com exit code 9 e mensagem
    "catálogo criado por versão mais nova do bkinc" (sem escrita).
- Falha no meio de uma migração → rollback total; `schema_version` permanece o
  antigo; exit 9.
- Ferramenta de migração: **nenhuma externa** (sem Alembic) — as migrações são
  funções Python nesta pasta (`adapters/migrations.py`), coerente com o ADR-4
  (zero dependências).
- `init --rebuild` **não** migra: ele recria o índice do zero varrendo `data/`
  (RN-13), o que serve de plano B quando uma migração não é desejada.

Estado inicial (`SCHEMA_VERSION = 1`): as tabelas acima + linhas de `meta`:
`schema_version='1'`, `tool_version`, `destination_path` (canônico),
`created_at_ns`, `hostname`.

---

## Ordem de Implementação

### Etapa 1 — Catálogo mínimo e ciclo de vida
**Arquivos:** `src/bkinc/adapters/sqlite_catalog.py` (criação, `open`, `meta`,
`PRAGMA`s), `src/bkinc/core/models.py` (dataclasses `Meta`, `Source`, `Run`,
`FileEntry`, `Change`), migration `v0→v1` (o DDL acima).
**Depende de:** nenhuma (é a base; o Marco 2 da spec entra aqui).

### Etapa 2 — Leitura/escrita do índice e histórico
**Arquivos:** `sqlite_catalog.py` (métodos `get_source`, `upsert_source`,
`get_previous_state(source_id)`, `begin_run`, `record_change`, `commit_run`,
`list_runs`), `adapters/migrations.py` (registro `MIGRATIONS`, comparação de
versão).
**Depende de:** Etapa 1.

### Etapa 3 — Integridade, rebuild e migração futura
**Arquivos:** `sqlite_catalog.py` (`verify_against_fs`, `rebuild_from_data`),
ganchos de `verify`/`restore`/`init --rebuild`; teste de migração `v1→v2`
artificial.
**Depende de:** Etapa 2 (usada pelos Marcos 4 e 5 da spec).
