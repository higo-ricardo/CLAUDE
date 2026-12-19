# Modelagem de Dados — BackupHD

Persistência própria do BackupHD = **o manifesto**, um banco **SQLite** de arquivo
único em `<destino>/.bhd/manifest.db`, aberto com `sqlite3` da stdlib
(ADR-17) e `journal_mode=TRUNCATE`. Ele guarda: versão de schema e parâmetros da
ferramenta, origens registradas no perfil, uma linha por arquivo conhecido no
destino, histórico de execuções, erros por execução e um log de deleções (para
auditoria do `--delete`). Normalização pragmática: `roots` separada de `files`
(evita repetir o caminho absoluto da origem em cada linha); `files.hash` +
`files.state` ficam desnormalizados de propósito porque a consulta de diff é o
caminho quente de cada execução.

Arquivos que **não** são banco, e por isso não estão aqui: `bhd.toml` (config do
usuário, TOML, ver Etapa 1 do `backuphd-code-model.md`), `logs/bhd-*.log` (texto
append-only com rotação por contagem) e `lock` (arquivo texto com PID/host/hora,
não é dado estruturado).

## Entidades/Schemas

Classes em **`dataclasses` da stdlib** (não `pydantic`, para honrar ADR-04: zero
dependência de runtime). Estas dataclasses são as mesmas referenciadas na
Modelagem de Código — a serialização é feita pelo `SqliteManifestStore`
(`infra/manifest_sqlite.py`), que é o único lugar que conhece SQL.

```python
from dataclasses import dataclass, field
from typing import Literal

# ── Manifesto: metadados ────────────────────────────────────────────────
@dataclass(frozen=True, slots=True)
class ManifestMeta:
    """Chave/valor do próprio manifesto (tabela manifest_meta)."""
    schema_version: int                      # versão do schema; maior que SUPPORTED → recusa rodar (CB-16)
    hash_algo: str                           # 'blake2b-128' na v1; mudar obriga --rebuild (RN-05)
    tool_version: str                        # versão do pacote que escreveu por último
    created_at: str                          # ISO 8601 com offset
    last_run_id: int | None = None
    clean_shutdown: bool = False             # False = último processo morreu; dispara modo reparação (RN-09)
    adopted: bool = False                    # True = manifesto criado sobre destino já populado (RN-04/CB-09)

# ── Origem registrada ───────────────────────────────────────────────────
@dataclass(frozen=True, slots=True)
class Root:
    """Uma pasta de origem do perfil, com o prefixo que ela ocupa no destino."""
    id: int | None = None
    profile: str                             # nome do perfil em bhd.toml
    source_path: str                         # caminho absoluto normalizado, sem barra final
    dest_prefix: str                         # prefixo relativo no destino ('' = raiz do destino)
    created_at: str = ""
    # (profile, dest_prefix) é único → dois dest_prefix iguais no perfil = erro de config (CB-20)

# ── Arquivo conhecido no destino ────────────────────────────────────────
FileState = Literal["present", "missing", "pending_delete", "error"]

@dataclass(frozen=True, slots=True)
class FileEntry:
    """Uma linha de files: o que o manifesto afirma sobre um caminho no destino."""
    id: int | None = None
    root_id: int
    rel_path: str                            # caminho POSIX relativo à raiz da origem, sempre com '/'
    dest_rel_path: str                       # caminho relativo dentro do destino (dest_prefix + rel_path)
    size: int
    mtime_ns: int                            # mtime da ORIGEM na última cópia (ns); tolerância por FS em RN-08
    mode: int                                # permissões POSIX quando aplicável; 0 no Windows
    hash: str | None                         # blake2b hex; None = stamp conhecido, conteúdo não hasheado
    hash_algo: str = "blake2b-128"
    state: FileState = "present"
    copied_at: str | None = None
    verified_at: str | None = None           # preenchido só por --verify (RF-08)
    last_run_id: int | None = None           # execução em que o item foi tocado pela última vez
    dest_size: int | None = None             # tamanho observado no destino ao commitar (detecção de truncamento)

# ── Execução ────────────────────────────────────────────────────────────
RunStatus = Literal["clean", "partial", "interrupted", "failed", "repair"]

@dataclass(frozen=True, slots=True)
class Run:
    """Uma linha de runs: histórico auditável de cada execução."""
    id: int | None = None
    started_at: str = ""
    finished_at: str | None = None
    mode: Literal["run", "dry_run", "status", "doctor"] = "run"
    status: RunStatus = "clean"
    exit_code: int = 0
    files_scanned: int = 0
    copied_new: int = 0
    copied_changed: int = 0
    unchanged: int = 0
    deleted: int = 0
    skipped: int = 0
    errors: int = 0
    bytes_copied: int = 0
    duration_ms: int | None = None
    jobs: int = 1
    delete_enabled: bool = False

@dataclass(frozen=True, slots=True)
class RunError:
    """Uma linha de run_errors: problema por item, com código estável em inglês (ADR-14)."""
    id: int | None = None
    run_id: int = 0
    rel_path: str = ""                       # vazio quando o erro é da execução, não de um arquivo
    error_code: str = ""                     # ex.: 'E_IO_TRANSIENT', 'E_SIZE_LIMIT', 'E_INVALID_NAME'
    severity: Literal["warning", "error", "fatal"] = "error"
    message: str = ""
    occurred_at: str = ""

@dataclass(frozen=True, slots=True)
class Deletion:
    """Uma linha de deletions: o que --delete removeu (auditoria, nunca usado para deletar de volta)."""
    id: int | None = None
    run_id: int = 0
    dest_rel_path: str = ""
    size: int = 0
    mtime_ns: int = 0
    hash: str | None = None
    removed_at: str = ""
    reason: str = "obsolete"                 # 'obsolete' (sumiu da origem) | 'replaced' (virou pasta/arquivo)

# ── Objetos de valor (não persistidos, mas parte do contrato de dados) ──
@dataclass(frozen=True, slots=True)
class FileStamp:
    """Metadado barato usado no caminho rápido do differ."""
    size: int
    mtime_ns: int
    mode: int

@dataclass(frozen=True, slots=True)
class ScanStats:
    """Resumo da varredura, gravado em runs.files_scanned e usado no relatório."""
    scanned: int = 0
    skipped_symlink: int = 0
    skipped_filtered: int = 0
    skipped_excluded: int = 0
    errors: int = 0
```

### SQL canônico (schema v1)

O `SqliteManifestStore` executa exatamente este DDL — a dataclass e a tabela não
podem divergir (teste T-45 compara as colunas de cada tabela com os campos da
dataclass correspondente).

```sql
PRAGMA journal_mode = TRUNCATE;   -- arquivo único, sem -wal/-shm no HD removível
PRAGMA synchronous = FULL;        -- fsync real: o HD pode ser removido a qualquer momento
PRAGMA foreign_keys = ON;

CREATE TABLE manifest_meta (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
-- chaves usadas: schema_version, hash_algo, tool_version, created_at,
--               last_run_id, clean_shutdown, adopted

CREATE TABLE roots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    profile     TEXT    NOT NULL,
    source_path TEXT    NOT NULL,
    dest_prefix TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL,
    UNIQUE (profile, dest_prefix)
);

CREATE TABLE files (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id       INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    rel_path      TEXT    NOT NULL,
    dest_rel_path TEXT    NOT NULL,
    size          INTEGER NOT NULL,
    mtime_ns      INTEGER NOT NULL,
    mode          INTEGER NOT NULL DEFAULT 0,
    hash          TEXT,
    hash_algo     TEXT    NOT NULL DEFAULT 'blake2b-128',
    state         TEXT    NOT NULL DEFAULT 'present'
                  CHECK (state IN ('present','missing','pending_delete','error')),
    copied_at     TEXT,
    verified_at   TEXT,
    last_run_id   INTEGER REFERENCES runs(id) ON DELETE SET NULL,
    dest_size     INTEGER,
    UNIQUE (root_id, rel_path)
);
-- caminho quente: reconciliação varre por root e compara por dest_rel_path
CREATE INDEX idx_files_dest_rel_path ON files (dest_rel_path);
CREATE INDEX idx_files_state         ON files (state);
CREATE INDEX idx_files_last_run      ON files (last_run_id);

CREATE TABLE runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at    TEXT    NOT NULL,
    finished_at   TEXT,
    mode          TEXT    NOT NULL CHECK (mode IN ('run','dry_run','status','doctor')),
    status        TEXT    NOT NULL CHECK (status IN ('clean','partial','interrupted','failed','repair')),
    exit_code     INTEGER NOT NULL DEFAULT 0,
    files_scanned INTEGER NOT NULL DEFAULT 0,
    copied_new    INTEGER NOT NULL DEFAULT 0,
    copied_changed INTEGER NOT NULL DEFAULT 0,
    unchanged     INTEGER NOT NULL DEFAULT 0,
    deleted       INTEGER NOT NULL DEFAULT 0,
    skipped       INTEGER NOT NULL DEFAULT 0,
    errors        INTEGER NOT NULL DEFAULT 0,
    bytes_copied  INTEGER NOT NULL DEFAULT 0,
    duration_ms   INTEGER,
    jobs          INTEGER NOT NULL DEFAULT 1,
    delete_enabled INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_runs_started ON runs (started_at DESC);

CREATE TABLE run_errors (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    rel_path    TEXT    NOT NULL DEFAULT '',
    error_code  TEXT    NOT NULL,
    severity    TEXT    NOT NULL CHECK (severity IN ('warning','error','fatal')),
    message     TEXT    NOT NULL,
    occurred_at TEXT    NOT NULL
);
CREATE INDEX idx_run_errors_run ON run_errors (run_id);

CREATE TABLE deletions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES runs(id) ON DELETE SET NULL,
    dest_rel_path TEXT    NOT NULL,
    size          INTEGER NOT NULL DEFAULT 0,
    mtime_ns      INTEGER NOT NULL DEFAULT 0,
    hash          TEXT,
    removed_at    TEXT    NOT NULL,
    reason        TEXT    NOT NULL DEFAULT 'obsolete'
                  CHECK (reason IN ('obsolete','replaced'))
);
CREATE INDEX idx_deletions_removed ON deletions (removed_at DESC);
```

### Estrutura em disco

```
E:\backup\                         # destino (mirror legível, sem formato proprietário)
├── Fotos\...                      # arquivos como o usuário espera encontrá-los
├── Documentos\...
└── .bhd\                          # metadados da ferramenta
    ├── manifest.db                # SQLite (este documento)
    ├── lock                       # texto: pid=8124 host=DESKTOP quando=<ISO> mode=run
    └── logs\
        ├── bhd-20261015-221403.log
        └── ...                    # últimos 20 arquivos (rotação por contagem)
```

## Relações

| Entidade A | Relação | Entidade B | Regra |
|---|---|---|---|
| `Root` | 1:N | `FileEntry` | `ON DELETE CASCADE`; `UNIQUE (root_id, rel_path)`; origem removida do perfil deixa de ser varrida, mas seus arquivos **não** são deletados do destino por isso |
| `Run` | 1:N | `RunError` | `ON DELETE CASCADE`; erro é sempre de uma execução; `rel_path` vazio significa erro de execução (pré-voo, lock, espaço) |
| `Run` | 1:N | `Deletion` | `ON DELETE SET NULL`; a auditoria da deleção sobrevive à limpeza do histórico de execuções |
| `Run` | 1:N | `FileEntry` | via `last_run_id` (`ON DELETE SET NULL`); apagar uma execução antiga não apaga o arquivo do manifesto |
| `ManifestMeta` | 1:1 | (manifesto) | `clean_shutdown`, `schema_version`, `hash_algo` são singleton por banco; `hash_algo` divergente do pedido invalida tudo menos a varredura (RN-05) |
| `FileEntry` | N:1 (lógico) | arquivo no destino | `dest_rel_path` aponta para um arquivo real; divergência (arquivo sumiu do destino) faz a reconciliação re-copiar, nunca deletar (RN-01) |
| `Run` | 1:1 | `ManifestMeta.last_run_id` | ponteiro para a última execução, usado por `bhd status` e pela deteção de crash (`clean_shutdown`) |

Invariantes verificáveis do banco (checadas no início e no fim de cada execução,
testadas em `backuphd-test-plan.md`):

1. `PRAGMA integrity_check` = `ok`.
2. `SELECT COUNT(*) FROM files WHERE root_id NOT IN (SELECT id FROM roots)` = 0 (FK liga).
3. Para todo `files.state = 'present'`, existe arquivo em
   `<destino>/<dest_rel_path>` com `size = dest_size` (senão é re-copiado).
4. No máximo uma linha com `manifest_meta.clean_shutdown = '0'` **e**
   `last_run_id` apontando para a execução em curso (nunca duas execuções órfãs —
   o lock impede).
5. `hash_algo` das linhas de `files` é sempre igual a `manifest_meta.hash_algo`.

## Migrations

Estratégia: **versionamento por `schema_version` em `manifest_meta`, com passos
sequenciais idempotentes** aplicados pelo `infra/migrations.py` no `open()` do
manifesto, dentro de uma transação (`BEGIN IMMEDIATE`) e com a migração
registrada em `runs` com `mode='run'` e `status='repair'`.

- **Sem Alembic/SQLAlchemy**: dependência vetada por ADR-04 e o schema é pequeno.
- Convenção: cada migração é um módulo `infra/migrations/m000<N>_<descricao>.py`
  expondo `VERSION: int` e `def up(conn: sqlite3.Connection) -> None`; a lista é
  fixa em código (`MIGRATIONS: tuple[Migration, ...]`), nunca descoberta por
  varredura de diretório.
- Regras: `up()` só adiciona tabela/coluna/índice ou backfill; **nunca** apaga
  dado do usuário; `ALTER TABLE` do SQLite é suficiente para adicionar coluna com
  default; renomear coluna exige o padrão "criar nova tabela, copiar, dropar" e
  só a partir da v2.
- **Sem downgrade**: `schema_version` do banco maior que `SUPPORTED_SCHEMA_VERSION`
  → recusa abrir com exit 50 (CB-16), mensagem citando as duas versões. Nunca
  tentar "ler o que dá" de um schema futuro.
- Migração é sempre precedida de cópia de segurança do banco:
  `manifest.db.bak-<schema_version>-<timestamp>` dentro de `.bhd/`, retendo as 3
  últimas. Se a migração falhar, o `.bak` é restaurado e a execução aborta com
  exit 50.
- Adicionar coluna em `files` no futuro (ex.: `retention_count` para a retenção
  de versões fora de escopo da v1) é migração `m0002`, não requer rebuild: só
  `hash_algo`/`schema_version` incompatível força `--rebuild` (RN-05).
- Histórico: `runs` e `run_errors` crescem para sempre em teoria; a limpeza é
  política do `ManifestStore.prune_history(keep_runs=200)` chamada no fim de cada
  `run` (mantém as 200 últimas execuções e todo `deletions`).

## Ordem de Implementação

### Etapa 1 — Schema inicial e leitura

**O que fica pronto:** criação do banco no formato v1, abertura com pragmas
corretos, `integrity_check`, leitura de `manifest_meta`, `roots` e `files`, e a
decisão de primeira execução (manifesto ausente vs. destino populado).
**Arquivos:** `src/backuphd/core/models.py` (dataclasses acima),
`src/backuphd/core/ports.py` (Protocol `ManifestStore`),
`src/backuphd/infra/manifest_sqlite.py` (`open`, `read_meta`, `iter_files`,
`upsert_root`, `close`), `src/backuphd/infra/migrations.py` (+ `m0001_initial.py`).
**Depende de:** nenhuma (é a base; o Marco 1 da spec depende desta etapa).

### Etapa 2 — Escrita transacional por item e ciclo de execução

**O que fica pronto:** `begin_run`/`finish_run`, `upsert_file` (uma transação por
arquivo copiado, ADR-19), `mark_state`, `record_error`, `clean_shutdown`
honesto em crash, e `prune_history`.
**Arquivos:** `src/backuphd/infra/manifest_sqlite.py` (extensão),
`src/backuphd/infra/migrations.py` (`m0001_initial.py` completo).
**Depende de:** Etapa 1.

### Etapa 3 — Deleções, reconciliação e modo reparação

**O que fica pronto:** `record_deletion`, `iter_orphans` (arquivos no destino sem
linha em `files`), reconciliação do modo reparação (`status='repair'`, sem
deleção), detecção de `clean_shutdown = 0` na abertura e reconstrução do
manifesto a partir da varredura do destino.
**Arquivos:** `src/backuphd/infra/manifest_sqlite.py` (extensão),
`src/backuphd/core/policy.py` (`RepairPolicy`).
**Depende de:** Etapa 2 (Marco 3 da spec depende de 1–2; Marco 4 depende desta).

### Etapa 4 — Robustez de mídia removível

**O que fica pronto:** tratamento de banco truncado/corrompido
(`sqlite3.DatabaseError` → reabrir como `manifest.db.corrupt-<ts>` e reconstruir),
migração com backup automático, `PRAGMA integrity_check` barato no fim de cada
execução, e gravação resiliente a I/O error (aborta com exit 30 sem deixar
`clean_shutdown=0` mentiroso).
**Arquivos:** `src/backuphd/infra/manifest_sqlite.py` (extensão),
`src/backuphd/infra/migrations.py` (`_backup_and_restore`).
**Depende de:** Etapa 3 (Marco 4 da spec depende desta).

### Etapa 5 — Fechamento

**O que fica pronto:** `prune_history` ligado ao fim do `run`, `bhd status`
lendo histórico (idade do último backup, contagens por estado), retenção de
`.bak` e de logs, e teste de igualdade dataclass ↔ colunas de tabela.
**Arquivos:** `tests/unit/test_schema_dataclass_parity.py`,
`src/backuphd/cli/commands/status_cmd.py` (leitura), ajustes em
`manifest_sqlite.py`.
**Depende de:** Etapas 1–4 (Marcos 5 e 6 da spec dependem desta).
