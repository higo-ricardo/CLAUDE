# Modelagem de Código — BackupHD

Fonte única da árvore de arquivos detalhada e dos contratos de método. A seção 7
da `backuphd-spec.md` mostra só o nível alto; tudo abaixo é arquivo por arquivo.
Regras de estilo: PEP 8 (`ruff format`), `mypy --strict` em `core/`,
`from __future__ import annotations` em todo módulo, docstring de contrato (o
que garante, o que não garante) em todo método da tabela "Métodos Centrais".
`Protocol` só onde existe variação real (ADR-08/ISP); nada de interface para
getter.

## Árvore de Arquivos Detalhada

```
backuphd/
├── pyproject.toml                    # PEP 621: entry point bhd, extras [dev], config ruff/mypy/pytest
├── README.md                         # instalação, 4 comandos, tabela de exit codes (Marco 6)
├── .github/
│   └── workflows/ci.yml              # matriz windows-latest/ubuntu-latest (ADR-07)
├── src/
│   └── backuphd/
│       ├── __init__.py               # __version__ (única fonte da versão do pacote)
│       ├── py.typed                  # marca o pacote como tipado para consumidores
│       ├── core/                     # regras puras, sem I/O direto, sem import de infra/cli
│       │   ├── __init__.py
│       │   ├── models.py             # dataclasses de domínio (também referenciadas em backuphd-data-model.md)
│       │   ├── errors.py             # hierarquia de exceções + ExitCode (IntEnum) + classify_error()
│       │   ├── ports.py              # Protocols: ManifestStore, Hasher, Reporter, Clock, DestinationProbe, FileWriter
│       │   ├── filters.py            # FilterSet: include/exclude globs + lista fixa de arquivos de sistema
│       │   ├── scanner.py            # varredura da origem → ScannedFile + FileStamp (streaming)
│       │   ├── differ.py             # compara origem × manifesto → PlanItem com PlanAction
│       │   ├── planner.py            # BackupPlan, PlanSummary, contagens, ordenação estável do plano
│       │   ├── executor.py           # aplica o plano: cópia/verificação/deleção, resultados por item
│       │   ├── verifier.py           # releitura e comparação de hash pós-cópia (--verify)
│       │   ├── policy.py             # políticas: symlink, size-limit, colisão de nome, deleção, reparação
│       │   └── outcome.py            # RunOutcome + agregação de contagens + worst-exit-code (RN-13)
│       ├── infra/                    # adaptadores: só aqui pode haver import de SO
│       │   ├── __init__.py
│       │   ├── clock.py              # SystemClock (ISO 8601 com offset local)
│       │   ├── hashing.py            # Blake2b128Hasher (blocos de 1 MiB), comparação em tempo constante
│       │   ├── atomic_io.py          # AtomicFileWriter: .bhd-tmp-<pid>-<n> → flush+fsync → os.replace
│       │   ├── manifest_sqlite.py    # SqliteManifestStore (único lugar com SQL — ver backuphd-data-model.md)
│       │   ├── migrations.py         # MIGRATIONS + apply(conn) + backup/restore do banco
│       │   ├── migrations/
│       │   │   └── m0001_initial.py  # VERSION=1, up(conn) — DDL canônico do schema v1
│       │   ├── locking.py            # LockFile: acquire/release, roubo de lock órfão (ADR-22)
│       │   ├── diskprobe.py          # OsDestinationProbe: montagem, FS, espaço livre, limite de arquivo, case-sensitivity
│       │   ├── retry.py              # RetryPolicy: backoff 2s/8s/30s (ADR-26) + classificação de errno/WinError
│       │   └── config_toml.py        # ConfigLoader/ConfigWriter (tomllib + escrita mínima de TOML)
│       ├── cli/                      # raiz de composição: só aqui se instancia infa + core
│       │   ├── __init__.py
│       │   ├── main.py               # main(argv) -> int: parseia, monta o grafo, captura exceções → exit code
│       │   ├── parser.py             # argparse com subcomandos init/doctor/status/run + exemplos no epilog
│       │   ├── context.py            # AppContext: dependências montadas (store, hasher, reporter, probe, clock)
│       │   ├── commands/
│       │   │   ├── __init__.py
│       │   │   ├── init_cmd.py       # grava/atualiza perfil em bhd.toml; não escreve no destino (ADR-02)
│       │   │   ├── doctor_cmd.py     # pré-voo de 6 checagens + avisos (mesmo preflight do run)
│       │   │   ├── status_cmd.py     # plano sem copiar + idade do último backup + espaço livre
│       │   │   └── run_cmd.py        # orquestra plan → execute; --dry-run corta antes do execute
│       │   └── reporting/
│       │       ├── __init__.py
│       │       ├── human.py          # HumanReporter: mensagens pt-BR, tabelas, blocos de resumo
│       │       ├── json_out.py       # JsonReporter: objeto único no stdout, chaves em inglês (RF-17)
│       │       └── progress.py       # ProgressBar: só quando stderr é TTY e sem --json/--quiet (ADR-15)
│       └── tests/  →  ver tests/ na raiz (pacote de teste não vive dentro de src/)
├── tests/
│   ├── conftest.py                   # fixtures: tmp_path como "HD", fs degradado, clock fixo, manifesto em memória
│   ├── unit/
│   │   ├── test_filters.py
│   │   ├── test_scanner.py
│   │   ├── test_differ.py
│   │   ├── test_planner_counts.py
│   │   ├── test_policy_symlink.py
│   │   ├── test_outcome_exit_code.py
│   │   ├── test_retry_policy.py
│   │   └── test_schema_dataclass_parity.py
│   ├── integration/
│   │   ├── test_plan_dry_run.py
│   │   ├── test_incremental_second_run.py
│   │   ├── test_verify_post_copy.py
│   │   ├── test_resume_lock_delete.py
│   │   ├── test_degraded_fs.py
│   │   ├── test_disconnect.py
│   │   ├── test_json_contract.py
│   │   ├── test_config_profiles.py
│   │   └── test_repair_corrupt_manifest.py
│   ├── e2e/
│   │   ├── test_interrupt_resume.py
│   │   └── test_scheduled_task.py
│   ├── fixtures/
│   │   ├── degraded_fs.py            # FS fake: case-insensitive, limite de arquivo, ENOSPC, I/O error
│   │   ├── corrupt_manifest.py       # gera manifesto truncado/ilegível
│   │   └── tree_builder.py           # cria origem de N arquivos com tamanhos/bytes controlados
│   ├── test_architecture_imports.py  # AST: nenhum os/shutil/sqlite3 em core/; nenhum cli/ em infra/
│   └── test_privacy_no_socket.py     # falha se socket.socket for chamado durante run (NFR de privacidade)
└── docs/
    ├── backuphd-spec.md
    ├── backuphd-design-ux.md
    ├── backuphd-code-model.md
    ├── backuphd-data-model.md
    └── backuphd-test-plan.md
```

## Protocolos/Interfaces

Só as seis fronteiras onde há variação real (implementação de produção vs. fake
de teste, ou variação por SO). Repositório de manifesto, hasher, relator, clock,
probe de destino e escritor de arquivo — nada além disso.

```python
from __future__ import annotations
from collections.abc import Iterator, Sequence
from typing import Protocol
from .models import FileEntry, FileStamp, Run, RunError, Deletion, ManifestMeta, Root, DestinationInfo

class Clock(Protocol):
    def now_iso(self) -> str: ...
    def monotonic_ms(self) -> int: ...
    def sleep(self, seconds: float) -> None: ...          # fake não dorme de verdade nos testes

class Hasher(Protocol):
    def hash_path(self, path: str) -> str: ...             # streaming, blocos de 1 MiB
    def hash_bytes(self, data: bytes) -> str: ...          # usado no --verify e nos testes
    @property
    def algo_id(self) -> str: ...                           # 'blake2b-128'; entra em manifest_meta.hash_algo

class FileWriter(Protocol):
    """Escrita atômica de um arquivo de origem para o destino."""
    def copy_atomic(self, src: str, dst: str, *, on_chunk: "Callable[[int], None] | None" = None) -> int: ...
    def cleanup_temp_files(self, dest_root: str) -> Sequence[str]: ...   # remove .bhd-tmp-* órfãos (RN-10)

class DestinationProbe(Protocol):
    def probe(self, dest: str) -> DestinationInfo: ...
    def free_bytes(self, dest: str) -> int: ...

class ManifestStore(Protocol):
    """ISP: só o que o núcleo consome — nunca um 'DB genérico'."""
    def open(self, dest_root: str, profile: str) -> None: ...
    def close(self) -> None: ...
    def read_meta(self) -> ManifestMeta: ...
    def supported(self) -> bool: ...                        # schema compatível (CB-16)
    def iter_files(self, root_id: int) -> Iterator[FileEntry]: ...
    def find_file(self, root_id: int, rel_path: str) -> FileEntry | None: ...
    def upsert_root(self, root: Root) -> Root: ...
    def begin_run(self, run: Run) -> int: ...               # devolve run_id
    def upsert_file(self, entry: FileEntry) -> None: ...    # uma transação por arquivo (ADR-19)
    def mark_state(self, file_id: int, state: str) -> None: ...
    def record_error(self, error: RunError) -> None: ...
    def record_deletion(self, deletion: Deletion) -> None: ...
    def finish_run(self, run_id: int, outcome: "RunOutcome") -> None: ...
    def mark_dirty(self) -> None: ...                       # clean_shutdown=0 no início da execução (RN-09)
    def integrity_ok(self) -> bool: ...
    def prune_history(self, keep_runs: int) -> int: ...

class Reporter(Protocol):
    """Eventos, não texto: cada implementação formata como quiser (ADR-13)."""
    def plan_ready(self, plan: "BackupPlan") -> None: ...
    def preflight(self, checks: Sequence["PreflightCheck"]) -> None: ...
    def item_started(self, dest_rel_path: str, size: int) -> None: ...
    def item_finished(self, dest_rel_path: str, action: str, ok: bool) -> None: ...
    def item_error(self, dest_rel_path: str, code: str, message: str) -> None: ...
    def warning(self, code: str, message: str) -> None: ...
    def summary(self, outcome: "RunOutcome", run_id: int) -> None: ...
```

## Classes e Hierarquia

```
core.errors.BhdError (base)
├── UsageError            # exit 10 — argumento ausente/inválido
├── ConfigError           # exit 11 — bhd.toml malformado ou perfil incoerente
├── PreflightError        # exit 20 — destino inválido (subclasse por causa: NotMounted, IsInsideSource, NoSpace, …)
├── AlreadyRunningError   # exit 21 — lock vivo (ADR-22)
├── DestinationGoneError  # exit 30 — I/O transitório esgotado (HD desconectado)
├── NotEnoughSpaceError   # exit 31 — ENOSPC / reserva violada
├── VerifyMismatchError   # exit 40 — hash divergente no --verify
├── ManifestError         # exit 50 — schema incompatível / corrompido irrecuperável
├── InterruptedRunError   # exit 60 — SIGINT/SIGTERM
└── InternalError         # exit 70 — bug (stack trace completo no log)
PartialFailure            # exit 3 — não é exceção: é o resultado agregado (RN-13)

core (serviços, sem estado mutável)
├── FilterSet             # include/exclude + lista fixa de sistema; puro, testável sem disco
├── Scanner               # origem → ScannedFile (streaming, 1 passada, lê stamp)
├── Differ                # (stamp origem, hash origem|None, FileEntry|None) → PlanAction
├── Planner               # ScannedFiles + manifesto → BackupPlan + PlanSummary
├── Executor              # BackupPlan + ManifestStore + FileWriter + Reporter → RunOutcome
│   └── CopySessionItem    # (dataclass) estado de cada item em execução
├── Verifier              # arquivo copiado → bool (compara hash)
└── policy (funções puras, não classes)
    ├── SymlinkPolicy     # decide SKIP/FOLLOW (ADR-25)
    ├── SizeLimitPolicy   # tamanho > info.max_file_size → ERROR_SIZE_LIMIT (RN-06)
    ├── NamePolicy        # caracteres inválidos / MAX_PATH / colisão de caixa (NFR nomes, CB-05..07)
    ├── DeletePolicy      # obsoletos deletáveis? manifesto existe? --delete ligado? (ADR-21, CB-17)
    └── RepairPolicy      # manifesto inválido → reconciliar sem deletar (RN-09, CB-08)

infra (adaptadores)
├── SystemClock               implements Clock
├── Blake2b128Hasher          implements Hasher
├── AtomicFileWriter          implements FileWriter
├── SqliteManifestStore       implements ManifestStore
├── LockFile                  (não é Protocol: só existe uma implementação por SO)
├── OsDestinationProbe        implements DestinationProbe
├── RetryPolicy               (classe concreta com parâmetros; testada com Clock fake)
└── ConfigLoader/ConfigWriter (TOML)

cli
├── AppContext                # monta o grafo: clock, hasher, store, probe, writer, reporter
├── parser (função build_parser) + main(argv) -> int
└── commands/{init,doctor,status,run}_cmd   # cada um: parse → preflight → plan → (execute) → reporter
└── reporting/{HumanReporter, JsonReporter, ProgressBar}
```

## Métodos Centrais

| Classe.método | Assinatura | Contrato |
|---|---|---|
| `FilterSet.is_included` | `(rel_path: str, *, is_dir: bool = False) -> bool` | `True` só se passa (`include` vazio ou casa um include) e não casa nenhum exclude nem a lista fixa de sistema; `exclude` ganha de `include` (RN-12). Não toca disco; case-sensitivity segue o FS de origem informado no construtor. |
| `FilterSet.from_args` | `(includes: Sequence[str], excludes: Sequence[str], *, case_sensitive: bool) -> FilterSet` | Compila globs uma vez (`fnmatch.translate`) e pré-prefixa a lista fixa (`*.tmp`, `~$*`, `.bhd-tmp-*`, `Thumbs.db`, `desktop.ini`, `$RECYCLE.BIN`, `.bhd/`); levanta `UsageError` para glob sintaticamente inválido. |
| `Scanner.scan` | `(source: str, filters: FilterSet, *, follow_symlinks: bool, on_progress: Callable[[int], None] \| None = None) -> Iterator[ScannedFile]` | Gera arquivos em streaming (memória independente da contagem, NFR consumo); devolve `ScannedFile(rel_path, abs_path, stamp, is_symlink)`; symlink com `follow_symlinks=False` **não** é gerado e entra em `ScanStats.skipped_symlink` (ADR-25); erro de permissão em subpasta não aborta a varredura, vira `ScanStats.errors` + `RunError` warning; usa `os.scandir` recursivo (nunca `os.walk` + `stat` extra). |
| `Scanner.read_stamp` | `(abs_path: str) -> FileStamp` | Lê `(size, mtime_ns, mode)` com `os.stat(..., follow_symlinks=False)`; levanta `DestinationGoneError` quando o FS de origem caiu, `OSError` de permissão sobe para o chamador classificar. |
| `Differ.classify` | `(src_stamp: FileStamp, src_hash: str \| None, entry: FileEntry \| None, *, rehash: bool = False) -> tuple[PlanAction, str]` | Função **pura** — o coração testável do produto. Regras: sem `entry` → `COPY_NEW`; `entry.state != 'present'` → `COPY_CHANGED` (RN-01); `stamp` igual e `entry.hash` presente → `SKIP_UNCHANGED`; `stamp` diferente e `src_hash` presente → `COPY_CHANGED` se hash difere, senão `SKIP_UNCHANGED` (só atualiza metadado); `stamp` igual mas `entry.hash is None` → pede hash (`NEED_HASH`) em vez de decidir. Segundo elemento é o motivo legível (`'new'`, `'size-mtime-changed'`, `'hash-differs'`, …) usado no `--verbose`. Nunca decide deleção. |
| `Planner.build` | `(roots: Sequence[Root], entries_by_root: Mapping[int, Iterator[FileEntry]], scanner: Scanner, filters: FilterSet, hasher: Hasher, probe_info: DestinationInfo, *, rehash: bool = False) -> BackupPlan` | Fase 1 (ADR-09): produz `BackupPlan(items, summary, deletions, warnings)` sem escrever nada; valida colisão de destino relativo entre origens do perfil e levanta `ConfigError` (CB-20); aplica `SizeLimitPolicy`/`NamePolicy` no fim (o plano já vem com os itens que serão erro, para o `--dry-run` ser honesto); ordena os itens por tamanho decrescente e depois por `dest_rel_path` (determinismo + cópia grande começa cedo). |
| `BackupPlan.summary` | `() -> PlanSummary` | Contagens por `PlanAction` + `bytes_to_copy` + `bytes_to_delete`; `PlanSummary` é o que vai no relatório humano e no `--json` (mesmos números nos dois modos, sempre). |
| `Executor.execute` | `(plan: BackupPlan, store: ManifestStore, writer: FileWriter, hasher: Hasher, reporter: Reporter, clock: Clock, retry: RetryPolicy, *, jobs: int = 1, verify: bool = False, delete: bool = False, dry_run: bool = False) -> RunOutcome` | Aplica o plano: (1) `store.mark_dirty()`; (2) `writer.cleanup_temp_files()` com aviso se sobraram; (3) loop dos itens — re-stat antes de copiar (CB-02), `copy_atomic`, `verify` opcional, `upsert_file` **em transação própria por item** (ADR-19/RN-10); (4) deleções com `delete` ligado, registrando `Deletion`; (5) `finish_run` com `clean_shutdown=1`. `jobs > 1` usa `ThreadPoolExecutor` com a thread principal consumindo a fila de resultados e sendo o único escritor no manifesto (NFR concorrência); `dry_run=True` retorna depois do plano sem tocar em nada (RF-07). Erro de um item nunca aborta a execução, exceto `DestinationGoneError`/`NotEnoughSpaceError` (ADR-26/CB-10). |
| `Executor._copy_one` | `(item: PlanItem) -> tuple[bool, str]` | Copia um item; retorna `(ok, error_code)`; verifica espaço reservado a cada 200 MiB (NFR espaço); em falha remove o `.bhd-tmp-*` do item; `os.replace` é o único momento em que o destino muda. |
| `Verifier.verify` | `(dest_path: str, expected_hash: str) -> bool` | Relê o arquivo do destino e compara com `expected_hash`; `False` → `ERROR_VERIFY_MISMATCH` e `VerifyMismatchError` agregado (exit 40, RF-08); nunca "corrige" copiando de novo em silêncio — re-copia é decisão do próximo run, e o item **não** é commitado como `present`. |
| `AtomicFileWriter.copy_atomic` | `(src: str, dst: str, *, on_chunk: Callable[[int], None] \| None = None) -> int` | Cria `<dst>.bhd-tmp-<pid>-<n>` no **mesmo diretório** do destino (rename atômico exige mesmo FS), copia em blocos de 1 MiB, `flush`+`os.fsync`, `os.replace`; devolve bytes copiados; preserva `mtime` da origem com tolerância por FS (RN-08) e **nunca** deixa o arquivo final parcialmente escrito (ADR-19); em exceção, remove o temporário e re-lança. |
| `AtomicFileWriter.cleanup_temp_files` | `(dest_root: str) -> Sequence[str]` | Remove todo `*.bhd-tmp-*` sob o destino e devolve os caminhos removidos (lixo de execução morta — RN-10); ignora `.bhd/`. |
| `LockFile.acquire` | `(dest_root: str, *, clock: Clock, host: str) -> None` | Cria `.bhd/lock` com `pid/host/when/mode` de forma exclusiva (`O_CREAT\|O_EXCL`); se existir e o PID não estiver vivo **neste host**, rouba com aviso (`W_LOCK_STOLEN`) e registra no log; se o PID estiver vivo, levanta `AlreadyRunningError` (exit 21, RF-13/CB-15). Grava o PID do processo atual — nunca o PID do shell. |
| `LockFile.release` | `() -> None` | Remove o lock se (e só se) ele ainda pertence a este PID; chamado em `finally`, inclusive em exceção e interrupção. |
| `OsDestinationProbe.probe` | `(dest: str) -> DestinationInfo` | Devolve `(exists, is_dir, writable, fs_type, free_bytes, max_file_size, case_sensitive)`; `max_file_size = 4 GiB − 1` em FAT32/exFAT, `None` em NTFS/ext4/APFS; detecta montagem (Windows: letra de unidade presente; POSIX: `os.stat` no pai + `os.path.ismount`); tudo isolado aqui — o núcleo só vê o dataclass (armadilha do Marco 4). |
| `RetryPolicy.run` | `(op: Callable[[], T], *, retry_on: tuple[type[BaseException], ...], on_retry: Callable[[int, BaseException], None]) -> T` | Tenta até `max_attempts` (3) com `clock.sleep` em backoff `(2, 8, 30)` s (ADR-26); re-lança a última exceção depois de esgotar, sem engolir tipos fora de `retry_on`; o fake de `Clock` nos testes não espera de verdade. |
| `classify_error` | `(exc: BaseException) -> tuple[ExitCode, str, str]` | Mapeia exceção → `(exit_code, error_code_estavel, mensagem_pt_br)`; reconhece `OSError` com `errno`/`winerror` (32/33 = drive sumiu → 30; 28 = ENOSPC → 31; 13 = permissão → 3 no item, 31 se for a raiz) e `sqlite3.DatabaseError` → 50; qualquer coisa desconhecida → 70 (RF-12). |
| `RunOutcome.worst_exit_code` | `() -> ExitCode` | Aplica a ordem de gravidade de RN-13 (70 > 50 > 40 > 31 > 30 > 21 > 20 > 11 > 10 > 3 > 0); `PARTIAL` (3) é retornado quando há erro de item e nenhum erro fatal; execução com erro nunca retorna 0. |
| `JsonReporter.build_document` | `(outcome: RunOutcome, plan: BackupPlan \| None, run_id: int) -> dict[str, object]` | Monta o objeto do RF-17 com chaves estáveis em inglês (`status`, `exit_code`, `counts`, `bytes`, `errors`, `plan`, `run_id`, `duration_ms`); é construído de dados, **nunca** a partir da string humana (armadilha do Marco 5); garante que os campos do plano só aparecem em `--dry-run`/`status` e que `errors[].code` é o código estável (ADR-14). |
| `HumanReporter.summary` | `(outcome: RunOutcome, run_id: int) -> None` | Imprime o bloco de resumo em pt-BR (contagens, bytes, duração, exit code) no `stderr` quando há JSON; na saída humana vai no `stdout`; nunca imprime cor como única portadora de informação (ADR-13/seção 6). |
| `main` | `(argv: Sequence[str] \| None = None) -> int` | Único ponto que captura exceções: parseia (`UsageError`→10), monta `AppContext`, executa o comando, traduz exceção com `classify_error`, sempre libera lock e fecha manifesto em `finally`; devolve o exit code; nunca levanta (o entry point `bhd` faz `sys.exit(main())`); `KeyboardInterrupt` → commit do que já foi feito, `clean_shutdown=0`, exit 60 (RF-14). |
| `ConfigLoader.load` | `(path: str) -> Config` | Lê `bhd.toml` com `tomllib`; `ConfigError` com arquivo/linha/coluna quando o TOML é inválido; valida que cada perfil tem ≥1 origem e exatamente 1 destino; devolve `Config(profiles: dict[str, Profile])`; caminho de origem não precisa existir aqui (isso é pré-voo), destino ausente em `run` é `UsageError`. |
| `build_parser` | `() -> argparse.ArgumentParser` | Subcomandos `init`/`doctor`/`status`/`run` com exemplos no epilog (RF-11), todos os parâmetros disponíveis por flag (RF-10), `--json`/`--quiet`/`--verbose` globais; mensagem de uso customizada para sair com 10 em vez de 2 (RF-12). |

## Design Patterns Aplicados

| Pattern | Onde | Por quê |
|---|---|---|
| **Ports & Adapters (Hexagonal)** | `core/ports.py` + `infra/` | Núcleo de decisão isolado do SO: é o que permite testar diff/política sem disco e simular FS degradado (ADR-08/ADR-29) |
| **Strategy** | `Hasher`, `Reporter`, `Clock`, `DestinationProbe` | Quatro variações reais: produção vs. fake nos testes; trocar BLAKE2b por SHA-256 é config, não edição de núcleo (RN-05) |
| **Repository** | `ManifestStore` | Mantém SQL fora do núcleo e permite store em memória nos testes unitários |
| **Plan-Execute (duas fases)** | `Planner.build` → `Executor.execute` | `--dry-run` deixa de ser um caminho paralelo e passa a ser "só a fase 1" (ADR-09); é o que garante RF-07 de verdade |
| **Producer/Consumer com thread única de escrita** | `Executor` + `ThreadPoolExecutor` (`--jobs`) | Paraleliza I/O sem corrida no manifesto nem duas escritas no mesmo arquivo (NFR concorrência) |
| **Template Method (leve)** | `Executor._copy_one` como sequência fixa re-stat → temp → fsync → replace → commit | A ordem é a segurança do produto; fixá-la em um método evita que `--verify`/`--jobs` inventem outra ordem |

Não se aplica: Singleton (o grafo é montado em `AppContext`, uma vez por execução,
sem estado global), Observer formal (o `Reporter` já é o canal de eventos).

## Ordem de Implementação

### Etapa 1 — Fronteiras, modelos e varredura

**O que fica pronto:** dataclasses de domínio, `ExitCode`/exceções, os `Protocols`,
`FilterSet` e `Scanner` funcionando sobre uma origem real, com streaming e
estatísticas.
**Arquivos:** `core/{models.py,errors.py,ports.py,filters.py,scanner.py}`,
`infra/clock.py`, `tests/unit/{test_filters.py,test_scanner.py}`.
**Depende de:** nenhuma.

### Etapa 2 — Diff (núcleo de decisão)

**O que fica pronto:** `Differ.classify` puro com todos os ramos (novo, alterado,
inalterado, precisa de hash) e `RunOutcome`/`worst_exit_code`.
**Arquivos:** `core/{differ.py,outcome.py}`, `infra/hashing.py`,
`tests/unit/{test_differ.py,test_outcome_exit_code.py}`.
**Depende de:** Etapa 1.

### Etapa 3 — Plano e comandos de leitura

**O que fica pronto:** `Planner.build` + `PlanSummary`; manifesto no formato v1
leitura (Etapa 1 de `backuphd-data-model.md`); `bhd init`, `bhd doctor`,
`bhd status` e `bhd run --dry-run` com saída humana e exit codes.
**Arquivos:** `core/planner.py`, `cli/{main.py,parser.py,context.py}`,
`cli/commands/{init_cmd.py,doctor_cmd.py,status_cmd.py,run_cmd.py}`,
`cli/reporting/{human.py,json_out.py}`, `infra/{manifest_sqlite.py,diskprobe.py}`,
`tests/unit/test_planner_counts.py`, `tests/integration/test_plan_dry_run.py`.
**Depende de:** Etapas 1–2 + Etapa 1 de `backuphd-data-model.md`. **Fecha o Marco 1.**

### Etapa 4 — Cópia atômica e execução

**O que fica pronto:** `AtomicFileWriter`, `Executor.execute` no caminho `jobs=1`,
commit por item, `--verify`, resumo final. Fecha o primeiro backup real.
**Arquivos:** `infra/atomic_io.py`, `core/{executor.py,verifier.py,policy.py}`,
`tests/integration/{test_incremental_second_run.py,test_verify_post_copy.py}`.
**Depende de:** Etapa 3 + Etapa 2 de `backuphd-data-model.md`. **Fecha o Marco 2.**

### Etapa 5 — Retomada, lock, paralelismo e deleção

**O que fica pronto:** `LockFile`, `RetryPolicy`, retomada após interrupção
(`clean_shutdown=0` + re-stat + reuso do manifesto), `--jobs N` com coordenadora
de escrita, `DeletePolicy`/`--delete` com registro em `deletions`.
**Arquivos:** `infra/{locking.py,retry.py}`, extensão de `core/{executor.py,policy.py}`,
`tests/integration/test_resume_lock_delete.py`, `tests/e2e/test_interrupt_resume.py`.
**Depende de:** Etapa 4 + Etapa 3 de `backuphd-data-model.md`. **Fecha o Marco 3.**

### Etapa 6 — Mídia real: limites e degradação

**O que fica pronto:** `SizeLimitPolicy`, `NamePolicy` (colisão de caixa,
caracteres inválidos, MAX_PATH), `RepairPolicy` e modo reparação, tratamento de
desconexão/`ENOSPC` no meio da cópia.
**Arquivos:** `core/policy.py` (completo), `infra/diskprobe.py` (completo),
`tests/fixtures/degraded_fs.py`,
`tests/integration/{test_degraded_fs.py,test_disconnect.py,test_repair_corrupt_manifest.py}`,
Etapa 4 de `backuphd-data-model.md`.
**Depende de:** Etapa 5. **Fecha o Marco 4.**

### Etapa 7 — Config, automação e apresentação final

**O que fica pronto:** `ConfigLoader`/`ConfigWriter` com perfis, `--json` no
contrato final, `--quiet`, `ProgressBar` condicionada a TTY, log em arquivo com
rotação, exemplo de agendamento.
**Arquivos:** `infra/config_toml.py`, `cli/reporting/{json_out.py,progress.py}`,
`cli/commands/run_cmd.py` (revisão), `tests/integration/{test_json_contract.py,test_config_profiles.py}`,
`tests/e2e/test_scheduled_task.py`.
**Depende de:** Etapa 6. **Fecha o Marco 5.**

### Etapa 8 — Fechamento e endurecimento

**O que fica pronto:** `prune_history` ligado, teste de paridade dataclass ↔
schema, teste de arquitetura por AST, teste de privacidade (sem socket), README,
CI.
**Arquivos:** `tests/{test_architecture_imports.py,test_privacy_no_socket.py}`,
`tests/unit/test_schema_dataclass_parity.py`, `README.md`,
`.github/workflows/ci.yml`, Etapa 5 de `backuphd-data-model.md`.
**Depende de:** Etapas 1–7. **Fecha o Marco 6.**
