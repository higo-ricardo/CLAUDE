# Modelagem de Código — bkinc

Autoexecutável: quem implementa lendo só este arquivo cria os módulos, as
classes e a ordem de implementação, sem reler a spec inteira. Segue PEP 8 e
SOLID deliberadamente — em especial **DIP** (o núcleo depende de `Protocolos`,
não de `os`/`sqlite3`) e **ISP** (cinco Protocolos pequenos em vez de uma
"GodInterface"). Não há interface para tudo: só onde existe variação real
(`FileSystem`, `Catalog`, `Lock`, `Clock`, `Reporter`).

Tipagem: `mypy --strict` obrigatório em `bkinc.core.*` e `bkinc.ports`;
`dataclasses` congeladas para o domínio. Python 3.11+.

---

## Árvore de Arquivos Detalhada

```text
bkinc/
├── pyproject.toml                  # PEP 621; ruff, mypy, console script `bkinc`
├── README.md
├── src/
│   └── bkinc/
│       ├── __init__.py             # __version__
│       ├── __main__.py             # `python -m bkinc` → cli.app.main()
│       ├── py.typed                # marca o pacote como tipado (PEP 561)
│       ├── ports.py                # Protocolos: FileSystem, Catalog, Lock, Clock, Reporter
│       ├── cli/
│       │   ├── __init__.py
│       │   ├── app.py              # monta argparse (raiz + subcomandos + epilog de exemplos)
│       │   ├── commands.py         # handlers: init/backup/status/verify/restore (casos de uso)
│       │   ├── output.py           # escolhe Reporter (human/json/quiet); progresso em stderr
│       │   └── exit_codes.py       # enum ExitCode + mapeamento erro→código
│       ├── core/
│       │   ├── __init__.py
│       │   ├── models.py           # dataclasses: Meta, Source, Run, FileEntry, Change,
│       │   │                       #   FileMeta, ChangeSet, RunResult, RunStats
│       │   ├── paths.py            # canonicalize, to_rel, source_id, windows long-path
│       │   ├── hashing.py          # blake2b streaming (chunk 1 MiB)
│       │   ├── scanner.py          # varre a origem → Iterator[FileMeta] (lazy)
│       │   ├── planner.py          # compara scan com estado anterior → ChangeSet
│       │   ├── policies.py         # IgnoreRules (glob), delete policy, symlink policy
│       │   ├── validate.py         # valida par origem/destino (RN-01/04, RF-19)
│       │   ├── engine.py           # orquestra: scan→plan→copy→commit (escrita atômica)
│       │   ├── verifier.py         # confere data/ contra o catálogo (RF-11)
│       │   ├── restorer.py         # traz de data/ para pasta local (RF-09)
│       │   └── errors.py           # exceções do domínio (com ExitCode associado)
│       └── adapters/
│           ├── __init__.py
│           ├── local_fs.py         # FileSystem sobre os/shutil/pathlib (escrita atômica)
│           ├── sqlite_catalog.py   # Catalog sobre sqlite3 (ver <slug>-data-model.md)
│           ├── migrations.py       # MIGRATIONS: dict[int, Callable[[Connection], None]]
│           ├── file_lock.py        # Lock via arquivo <destino>/.bkinc/lock (PID+host)
│           ├── console_reporter.py # Reporter humano (resumo + progresso)
│           └── json_reporter.py    # Reporter --json (um objeto em stdout)
└── tests/
    ├── conftest.py                 # fixtures: fake_fs, tmp_dest, sample_tree
    ├── fakes/
    │   ├── __init__.py
    │   ├── memory_fs.py            # FileSystem em memória (unit, sem disco)
    │   ├── memory_catalog.py       # Catalog em memória
    │   └── frozen_clock.py         # Clock determinístico
    ├── unit/                       # core com fakes (sem disco, sem sqlite3)
    │   ├── test_paths.py
    │   ├── test_hashing.py
    │   ├── test_scanner.py
    │   ├── test_planner.py
    │   ├── test_policies.py
    │   ├── test_validate.py
    │   └── test_engine.py
    ├── integration/                # adaptadores reais contra tmp_path
    │   ├── test_first_backup.py
    │   ├── test_incremental.py
    │   ├── test_atomic_write.py
    │   ├── test_lock.py
    │   ├── test_verify.py
    │   ├── test_restore.py
    │   ├── test_catalog_migrations.py
    │   └── test_architecture.py    # falha se core importar cli/adapters/sqlite3/argparse
    └── e2e/                        # subprocess do binário; contrato do usuário
        ├── test_help_and_version.py
        ├── test_init_and_status.py
        ├── test_exit_codes.py
        ├── test_json_output.py
        └── test_dry_run.py
```

Única fonte da árvore completa — a Seção 7 da spec só mostra o nível alto.

---

## Protocolos/Interfaces

Cinco fronteiras reais de variação (ISP: cada uma expõe só o que o consumidor
usa). Tudo em `ports.py`, sem dependência de `os`/`sqlite3`.

```python
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Protocol
from .core.models import FileMeta, FileEntry, Source, Run, Change, RunStats

class FileSystem(Protocol):
    """Fronteira de I/O. Fake em memória nos testes unit; os/shutil no real."""
    def exists(self, path: Path) -> bool: ...
    def iter_files(self, root: Path) -> Iterator[FileMeta]: ...      # lazy, sem carregar tudo
    def stat_entry(self, path: Path) -> FileMeta: ...
    def hash_file(self, path: Path, *, chunk: int = 1_048_576) -> str: ...
    def copy_atomic(self, src: Path, dst: Path) -> None: ...         # tmp+fsync+os.replace
    def makedirs(self, path: Path) -> None: ...
    def remove(self, path: Path) -> None: ...
    def free_bytes(self, path: Path) -> int: ...
    def set_mtime(self, path: Path, mtime_ns: int) -> None: ...
    def read_symlink(self, path: Path) -> str: ...

class Catalog(Protocol):
    """Índice de estado. Implementação real: SQLite (.data-model.md)."""
    def schema_version(self) -> int: ...
    def get_source(self, source_id: str) -> Source | None: ...
    def upsert_source(self, source: Source) -> None: ...
    def previous_state(self, source_id: str) -> dict[str, FileEntry]: ...
    def begin_run(self, run: Run) -> None: ...
    def record_change(self, change: Change) -> None: ...
    def apply_entry(self, entry: FileEntry) -> None: ...
    def finish_run(self, run_id: str, status: str, stats: RunStats,
                   finished_at_ns: int, exit_code: int) -> None: ...
    def list_runs(self, source_id: str | None, limit: int = 20) -> list[Run]: ...

class Lock(Protocol):
    """Exclusão mútua por destino (ADR-10)."""
    def acquire(self, *, wait: bool = False) -> None: ...   # levanta LockHeldError
    def release(self) -> None: ...
    def is_stale(self) -> bool: ...                          # PID morto → True

class Clock(Protocol):
    """Injetável para testes determinísticos."""
    def now_ns(self) -> int: ...

class Reporter(Protocol):
    """Saída. stdout é dado; stderr é conversa (NFR Observabilidade)."""
    def on_progress(self, done: int, total: int, bytes_done: int) -> None: ...
    def on_file(self, rel_path: str, action: str) -> None: ...     # só em --verbose
    def on_warning(self, message: str) -> None: ...
    def finalize(self, result: RunResult) -> None: ...
    def error(self, code: int, message: str) -> None: ...          # --json emite envelope
```

**DIP**: `core.engine`, `core.planner`, `core.verifier`, `core.restorer` recebem
`FileSystem`/`Catalog`/`Clock`/`Reporter` por construtor (tipos = Protocolos);
`adapters.local_fs.LocalFileSystem` e `adapters.sqlite_catalog.SqliteCatalog` são
as implementações concretas, montadas só em `cli.commands`. O núcleo não conhece
`sqlite3` nem `argparse`.

---

## Classes e Hierarquia

```text
errors.BkincError(Exception)          # base; carrega .exit_code
├── UsageError            # 2  — args/origem-destino inválidos
├── SourceUnavailable     # 3
├── DestinationUnavailable# 4
├── PartialFailure        # 5  — ≥1 arquivo falhou
├── LockHeldError         # 6
├── VerificationError     # 7
├── InsufficientSpace     # 8
├── CatalogError          # 9  — corrompido/schema incompatível
└── InterruptedRun        # 130

local_fs.LocalFileSystem              # implementa FileSystem (__init__(long_paths: bool))
sqlite_catalog.SqliteCatalog          # implementa Catalog (__init__(db_path: Path))
file_lock.FileLock                    # implementa Lock
console_reporter.ConsoleReporter      # implementa Reporter (humano)
json_reporter.JsonReporter            # implementa Reporter (--json)
clock.SystemClock                     # implementa Clock (adapters/ ou core/)

core.engine.BackupEngine              # caso de uso central (orquestra tudo)
core.planner.DeltaPlanner             # decide o que copiar
core.scanner.SourceScanner            # varre origem → FileMeta
core.verifier.Verifier                # confere data/ × catálogo
core.restorer.Restorer                # data/ → pasta local
core.policies.IgnoreRules             # glob; decide exclusão
core.validate.DestinationGuard        # valida par origem/destino (função pura + classe de config)
```

Não há hierarquia profunda: herança só em `errors`. Preferência por composição —
`BackupEngine` **tem** um `FileSystem`, um `Catalog`, um `Clock` e um `Reporter`,
não herda de nada.

---

## Métodos Centrais

| Classe.método | Assinatura | Contrato |
|---|---|---|
| `DeltaPlanner.plan` | `(current: Iterable[FileMeta], previous: dict[str, FileEntry], *, verify_hash: bool, delete: bool) -> ChangeSet` | Devolve `to_copy` (novos + alterados), `skipped`, `to_delete` (só se `delete=True`). Alteração = `size != prev.size` **ou** `mtime_ns != prev.mtime_ns`; com `verify_hash`, também `hash != prev.content_hash`. Nunca classifica como alterado por ruído de precisão de mtime (mesma unidade ns). |
| `BackupEngine.run` | `(sources: list[Path], *, dest: Path, options: BackupOptions) -> RunResult` | Fluxo: validate → lock → scan → plan → precheck de espaço (RN-12) → cópia atômica → commit do catálogo. Erro fatal antes da cópia → nada escrito. Erro por arquivo → contabiliza `failed` e continua. `KeyboardInterrupt` → `InterruptedRun` (130) e limpa temporários. |
| `SourceScanner.scan` | `(root: Path, rules: IgnoreRules, *, follow_symlinks: bool) -> Iterator[FileMeta]` | Lazy (não materializa a lista). Descarta `.bkinc/` (RN-04). Symlink vira `FileMeta(kind='symlink')` salvo `follow_symlinks`, com detecção de ciclo por conjunto de `(st_dev, st_ino)`. |
| `LocalFileSystem.copy_atomic` | `(src: Path, dst: Path) -> None` | Copia para `dst.bkinc-tmp-<runid>`, `flush`+`fsync`, `os.replace` para `dst`; aplica `set_mtime` da origem (RN-10); remove o temporário em erro. |
| `DestinationGuard.validate` | `(srcs: list[Path], dest: Path) -> None` | Levanta `UsageError` se `dest` dentro de/igual a alguma origem, se origem é raiz de volume sem `--allow-root-source`, ou se `dest` é somente leitura. Função pura (não escreve). |
| `IgnoreRules.excludes` | `(rel_path: str, *, is_dir: bool) -> bool` | Glob com `/` normalizado; padrão com `/` casa subárvore; case-insensitive no Windows, sensível no Linux (NFR Portabilidade). |
| `Verifier.verify` | `(source_id: str, catalog: Catalog, fs: FileSystem, *, hash_all: bool) -> list[Divergence]` | Compara `data/<source_id>` contra `files`; devolve divergências (faltando/extra/tamanho/hash). Lista vazia = íntegro. |
| `Restorer.restore` | `(dest: Path, source_id: str, into: Path, *, path_glob: str \| None) -> int` | Copia de `data/` para `into`, recriando diretórios e mtime; devolve nº de arquivos. Nunca escreve fora de `into` (RN-01 análoga). |
| `hashing.hash_file` | `(path: Path, *, chunk: int = 1_048_576) -> str` | `blake2b` em streaming; `digest_size=16`; retorna hex. Memória o(1) (arquivo de 10 GB usa < 100 MB, NFR Performance). |
| `paths.source_id` | `(canonical: str, hostname: str) -> str` | `blake2b(f"{canonical}\x00{hostname}".encode())[0:16].hex()`; estável e determinístico (RN-08). |
| `paths.canonicalize` | `(p: Path) -> str` | `resolve()` + `casefold` no Windows; sem depender de trailing slash (RF-17). |

---

## Design Patterns Aplicados

| Pattern | Onde | Por quê |
|---|---|---|
| **Ports & Adapters (Hexagonal)** | `ports.py` + `core/` × `adapters/` | Isola o núcleo de I/O; permite testar o delta sem HD plugado (ADR-9). |
| **Strategy** | `Reporter` (human/json), `IgnoreRules`, política de deleção | Variação de comportamento sem `if` espalhado; troca por injeção. |
| **Template Method (leve)** | `BackupEngine.run` (passos fixos, adaptadores injetados) | Ordem validate→lock→scan→plan→copy→commit é invariante; não há duplicação. |
| **Value Object** | `FileMeta`, `FileEntry`, `Change`, `ChangeSet` (dataclasses congeladas) | Igualdade por valor torna o `planner` puro e trivial de testar. |
| **Null Object** | `NullReporter` (`--quiet`) | Evita `if reporter` no núcleo; `--quiet` é só outra estratégia. |
| **Iterator (lazy)** | `SourceScanner.scan` | Memória independente do nº de arquivos (NFR Performance). |

Evitado de propósito: **Singleton** (uso de injeção), **Service Locator**, e
qualquer registry global — todos quebrariam o teste do núcleo sem disco.

---

## Ordem de Implementação

### Etapa 1 — Contratos e CLI nua
**Arquivos:** `ports.py`, `core/models.py`, `core/errors.py`, `cli/exit_codes.py`,
`cli/app.py`, `__main__.py`, `__init__.py`.
**Depende de:** nenhuma. *(Marco 1 da spec)*

### Etapa 2 — Núcleo de leitura: scanner, paths, hash, políticas
**Arquivos:** `core/paths.py`, `core/hashing.py`, `core/scanner.py`,
`core/policies.py`, `adapters/local_fs.py` (leitura), `adapters/system clock`.
**Depende de:** Etapa 1. *(Marco 2)*

### Etapa 3 — Planner + engine + catálogo SQLite
**Arquivos:** `core/planner.py`, `core/engine.py`, `adapters/sqlite_catalog.py`,
`adapters/migrations.py`, `cli/commands.py` (`init`, `backup`),
`adapters/console_reporter.py`.
**Depende de:** Etapa 2 e **Etapa 1–2 de `<slug>-data-model.md`** (o catálogo
precisa existir para o planner ler o estado anterior). *(Marcos 2 e 3)*

### Etapa 4 — Segurança operacional
**Arquivos:** `core/validate.py`, `adapters/file_lock.py`, ajustes em
`core/engine.py` (pré-checagem de espaço, `KeyboardInterrupt`).
**Depende de:** Etapa 3. *(Marco 4)*

### Etapa 5 — Verify, restore e rebuild
**Arquivos:** `core/verifier.py`, `core/restorer.py`, `cli/commands.py`
(`status`, `verify`, `restore`, `init --rebuild`).
**Depende de:** Etapa 3. *(Marco 5)*

### Etapa 6 — Modo máquina e distribuição
**Arquivos:** `adapters/json_reporter.py`, `cli/output.py` (seleção de reporter +
progresso throttled), `pyproject.toml` (entry point, ruff/mypy config).
**Depende de:** Etapa 3 (usa `RunResult`). *(Marco 6)*
