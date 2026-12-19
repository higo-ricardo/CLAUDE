# Modelagem de Dados — Backup Incremental

Armazenamento: **um único arquivo SQLite**, `.backup-index.sqlite`, gravado na raiz do destino (ao lado dos dados do backup). Não há banco de negócio nem ORM pesado — é um **índice de controle** de baixa normalização, otimizado para duas operações: (a) buscar rapidamente o estado de um arquivo por chave, (b) atualizar/inserir em lote dentro de uma transação. O schema é versionado por `PRAGMA user_version`.

> Nota: este arquivo é a fonte única do schema. As classes de [`backup-incremental-code-model.md`](backup-incremental-code-model.md) são o espelho em memória destas tabelas.

---

## Entidades/Schemas

### Tabela `indexed_file` — estado de cada arquivo já copiado para o destino

```python
class IndexedFile(BaseModel):
    src_root: str                 # raiz de origem normalizada (uma linha por src×arquivo)
    rel_path: str                 # caminho relativo à raiz, com "/" (portável entre SOs)
    dst_path: str                 # caminho absoluto no destino onde foi copiado
    size: int                     # bytes no momento da cópia
    mtime_ns: int                 # mtime normalizado em nanossegundos (segundos × 1e9 na origem FAT/exFAT)
    checksum: str | None = None   # sha256 do conteúdo; preenchido só quando --checksum é usado
    backed_up_at: str             # ISO-8601 UTC da cópia bem-sucedida
    # chave lógica: (src_root, rel_path) — identifica o arquivo entre execuções
```

### Tabela `backup_run` — histórico resumido de execuções (auditoria leve)

```python
class BackupRun(BaseModel):
    run_id: int                   # PK autoincrement
    started_at: str               # ISO-8601 UTC
    finished_at: str | None = None
    status: str                   # "ok" | "partial" | "failed" | "running"
    sources: str                  # JSON array com as raízes de origem desta execução
    dst_root: str
    copied: int = 0
    skipped: int = 0
    errored: int = 0
    bytes_copied: int = 0
    # "running" permite detectar execução interrompida (crash) na abertura seguinte
```

### DDL de referência (SQLite)

```sql
PRAGMA user_version = 1;
PRAGMA journal_mode = WAL;          -- leitura concorrente com o lock de escrita

CREATE TABLE IF NOT EXISTS indexed_file (
    src_root      TEXT NOT NULL,
    rel_path      TEXT NOT NULL,
    dst_path      TEXT NOT NULL,
    size          INTEGER NOT NULL,
    mtime_ns      INTEGER NOT NULL,
    checksum      TEXT,
    backed_up_at  TEXT NOT NULL,
    PRIMARY KEY (src_root, rel_path)
);

CREATE INDEX IF NOT EXISTS ix_indexed_file_size_mtime
    ON indexed_file (src_root, size, mtime_ns);   -- acelera a comparação em duas fases

CREATE TABLE IF NOT EXISTS backup_run (
    run_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at   TEXT NOT NULL,
    finished_at  TEXT,
    status       TEXT NOT NULL CHECK (status IN ('ok','partial','failed','running')),
    sources      TEXT NOT NULL,
    dst_root     TEXT NOT NULL,
    copied       INTEGER NOT NULL DEFAULT 0,
    skipped      INTEGER NOT NULL DEFAULT 0,
    errored      INTEGER NOT NULL DEFAULT 0,
    bytes_copied INTEGER NOT NULL DEFAULT 0
);
```

---

## Relações

| Entidade A | Relação | Entidade B | Regra |
|---|---|---|---|
| `backup_run` | 1:N | `indexed_file` | Sem FK dura: a linha de `indexed_file` é estado corrente (upsert), não histórico; remover uma run antiga não afeta o índice. `backed_up_at` liga logicamente à execução |
| `indexed_file` | 1:1 | arquivo físico no destino | `dst_path` deve existir no destino; se não existir, a linha é considerada obsoleta no próximo `verify` |
| `indexed_file` | N:1 | raiz de origem (`src_root`) | Cada raiz de origem tem seu próprio conjunto de `rel_path`; a chave é `(src_root, rel_path)` |

**Unicidade:** `(src_root, rel_path)` é a chave primária — o mesmo arquivo relativo em origens diferentes não colide porque `src_root` faz parte da chave.

**Cascade:** desnecessária. `--delete` remove explicitamente as linhas dos arquivos removidos da origem; não há ON DELETE implícito.

---

## Migrations

- Estratégia: **versionamento por `PRAGMA user_version`**, sem ferramenta externa (é um índice local, não um produto multi-tenant).
- Na abertura, `SqliteIndex` lê `user_version`; se for menor que `SCHEMA_VERSION`, aplica as migrações em ordem dentro de uma transação.
- Migração `0 → 1`: criar as tabelas e índices acima.
- **Índice incompatível ou corrompido:** em vez de tentar reparar, a ferramenta renomeia o arquivo para `.backup-index.sqlite.corrupt-<ts>` e recria vazio — a próxima execução refaz o índice (backup lento, mas correto). Isso é preferível a arriscar um estado inconsistente.

---

## Ordem de Implementação

### Etapa 1 — Schema e abertura/criação do índice
**Arquivos:** `backup_tool/index/sqlite_index.py` (DDL, `user_version`, criação do arquivo), `backup_tool/index/repository.py` (Protocol `IndexRepository`).
**Depende de:** nenhuma.

### Etapa 2 — Leitura/escrita do estado dos arquivos + lock
**Arquivos:** `backup_tool/index/sqlite_index.py` (`get`, `upsert_many`, `delete_many`, lock de arquivo).
**Depende de:** Etapa 1.

### Etapa 3 — Histórico de execuções (`backup_run`) e detecção de crash
**Arquivos:** `backup_tool/index/sqlite_index.py` (`start_run`, `finish_run`, consulta de última run).
**Depende de:** Etapa 2.

### Etapa 4 — Migração/recuperação e `verify` sobre o índice
**Arquivos:** `backup_tool/index/sqlite_index.py` (migração, quarentena de corrompido).
**Depende de:** Etapa 3.
