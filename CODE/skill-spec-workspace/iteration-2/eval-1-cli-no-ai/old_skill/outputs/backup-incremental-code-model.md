# Modelagem de Código — Backup Incremental

## Árvore de Arquivos Detalhada

```
backup_tool/
├── __init__.py
├── __main__.py               # `python -m backup_tool` → cli.main:main
├── cli/
│   ├── __init__.py
│   ├── main.py               # grupo Click + subcomandos `run` e `verify`; monta dependências
│   └── options.py            # valida flags e produz core.models.RunConfig (sem I/O)
├── core/
│   ├── __init__.py
│   ├── models.py             # dataclasses: FileEntry, PlannedCopy, CopyResult, RunSummary, RunConfig
│   ├── scanner.py            # varre uma raiz de origem → FileEntry[]
│   ├── planner.py            # diff(origem, índice) → PlannedCopy[] / ignorados
│   └── copier.py             # executa o plano (tmp + os.replace), preserva mtime
├── index/
│   ├── __init__.py
│   ├── repository.py         # Protocol IndexRepository (fronteira de variação real)
│   └── sqlite_index.py       # implementação SQLite (ver data-model.md)
├── report/
│   ├── __init__.py
│   ├── reporter.py           # Protocol Reporter
│   ├── text_reporter.py      # resumo legível por humano
│   └── json_reporter.py      # resumo em JSON de uma linha
└── tests/
    ├── conftest.py           # fixtures: tmp_path com árvore de exemplo, MemoryIndex
    ├── test_scanner.py
    ├── test_planner.py
    ├── test_copier.py
    ├── test_sqlite_index.py
    ├── test_cli.py
    └── test_backup_e2e.py
```

Única fonte da árvore completa — a seção 7 da spec principal só mostra o nível alto.

## Protocolos/Interfaces

```python
class IndexRepository(Protocol):
    def get(self, src_root: str, rel_path: str) -> IndexedFile | None: ...
    def upsert_many(self, files: Iterable[IndexedFile]) -> None: ...
    def delete_many(self, keys: Iterable[tuple[str, str]]) -> None: ...
    def start_run(self, sources: list[str], dst_root: str) -> int: ...
    def finish_run(self, run_id: int, summary: RunSummary) -> None: ...
    def acquire_lock(self) -> None: ...

class Reporter(Protocol):
    def render(self, summary: RunSummary) -> str: ...
```

- `IndexRepository` é fronteira real: existe implementação de produção (SQLite) e uma de teste (`MemoryIndex`), então justifica-se como Protocol.
- `Reporter` tem duas implementações reais (texto e JSON) escolhidas em runtime.
- Nada de interface para o que só tem uma implementação (ex.: `Scanner`, `Copier` são classes concretas).

## Classes e Hierarquia

```
(IndexRepository)  ← Protocol
└── SqliteIndex            # persistência do índice; dono do schema e do lock

(Reporter)         ← Protocol
├── TextReporter           # resumo humano
└── JsonReporter           # --json

Scanner                    # percorre a origem, aplica exclusões, coleta FileEntry
Planner                    # compara FileEntry[] × IndexRepository → Plan
Copier                     # executa Plan → CopyResult[]; nunca fala com o índice
RunConfig / FileEntry / PlannedCopy / CopyResult / RunSummary   # dataclasses (frozen)
```

## Métodos Centrais

| Classe.método | Assinatura | Contrato |
|---|---|---|
| `Scanner.scan` | `(root: Path, exclude: list[str]) -> list[FileEntry]` | Percorre `root` recursivamente; pula symlinks e artefatos de controle (RN-04); retorna `FileEntry` ordenados por `rel_path`; erro de permissão em um item → registra em `errors` e continua |
| `Planner.plan` | `(entries: list[FileEntry], index: IndexRepository, use_checksum: bool) -> Plan` | Para cada `FileEntry`, decide `COPY` se não existir no índice, se `(size, mtime_ns)` divergir, ou (com checksum) se o hash divergir (RN-03); senão `SKIP`. Não faz I/O de destino |
| `Copier.copy_one` | `(item: PlannedCopy) -> CopyResult` | Copia para `<dst>.tmp-<pid>` no **mesmo diretório de destino**, faz `os.replace` para o nome final e preserva `mtime`; em qualquer `OSError` retorna `CopyResult(ok=False, motivo=...)` sem lançar |
| `SqliteIndex.get` | `(src_root: str, rel_path: str) -> IndexedFile \| None` | Consulta pelo PK; `None` se não houver linha |
| `SqliteIndex.upsert_many` | `(files: Iterable[IndexedFile]) -> None` | Grava/atualiza em uma transação única; atômico |
| `SqliteIndex.finish_run` | `(run_id: int, summary: RunSummary) -> None` | Grava o desfecho (`ok`/`partial`/`failed`) e os contadores; nunca marca `ok` se `summary.errored > 0` |
| `SqliteIndex.acquire_lock` | `() -> None` | Cria/trava `.backup-index.lock`; se já travado, levanta `IndexLockedError` (vira exit code 1) |
| `run_backup` (cli) | `(cfg: RunConfig, index: IndexRepository, reporter: Reporter) -> int` | Orquestra scan → plan → copy → finish_run; **retorna o código de saída** (0/1/2/3); não chama `sys.exit` (testável) |
| `TextReporter.render` | `(summary: RunSummary) -> str` | Ex.: `Copiados: 42, Ignorados: 0, Erros: 0 (1.3 MB)` |
| `JsonReporter.render` | `(summary: RunSummary) -> str` | Uma linha JSON com `copiados/ignorados/erros/bytes/status` |

## Design Patterns Aplicados

| Pattern | Onde | Por quê |
|---|---|---|
| Repository | `SqliteIndex` atrás de `IndexRepository` | Isola o `core` do SQLite; permite `MemoryIndex` nos testes e troca de backend |
| Strategy | `TextReporter` / `JsonReporter` | Escolha do formato de saída em runtime sem `if` espalhado |
| Dependency Injection | `run_backup` recebe `index` e `reporter` prontos | `cli` é a única camada que instancia concretos; o resto depende de abstrações (DIP) |

## Ordem de Implementação

### Etapa 1 — Modelos e leitura da origem
**Arquivos:** `core/models.py`, `core/scanner.py`, `cli/options.py`.
**Depende de:** nenhuma.

### Etapa 2 — Cópia simples (sem índice)
**Arquivos:** `core/copier.py`, `core/planner.py` (primeira versão: copia tudo), `report/text_reporter.py`, `cli/main.py` (subcomando `run` mínimo).
**Depende de:** Etapa 1.

### Etapa 3 — Índice e planejamento incremental
**Arquivos:** `index/repository.py`, `index/sqlite_index.py`.
**Depende de:** Etapa 1 e Etapa 1 do `backup-incremental-data-model.md`.

### Etapa 4 — Robustez (dry-run, exclusões, JSON, códigos de saída, lock)
**Arquivos:** `report/json_reporter.py`, `cli/main.py` (subcomando `verify`), ajustes em `core/copier.py`.
**Depende de:** Etapa 3.

### Etapa 5 — Checksum e empacotamento
**Arquivos:** `core/copier.py` (hash), `pyproject.toml`.
**Depende de:** Etapa 4.
