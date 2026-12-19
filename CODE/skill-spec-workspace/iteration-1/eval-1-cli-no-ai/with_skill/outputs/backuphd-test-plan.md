# Plano de Testes — BackupHD

Fontes obrigatórias dos casos: cada linha de **Casos de Borda** (seção 5 da
`backuphd-spec.md`) vira ao menos um caso (CB-01…CB-20), cada **Regra de
Negócio** (RN-01…RN-13) é exercitada por ao menos um, e todo método com contrato
não-trivial na tabela "Métodos Centrais" de `backuphd-code-model.md` tem caso
próprio. Não há teste de getter/setter trivial. Ferramentas: `pytest` (ADR-29),
`tmp_path` como "HD externo", fixtures de FS degradado (ADR-30), cobertura com
`pytest-cov` (ADR-31).

Convenções das fixtures (em `tests/conftest.py`, `tests/fixtures/`):

- `hd` — diretório em `tmp_path` que faz o papel do destino; `hd2` é um segundo
  destino para testes de lock/concorrência.
- `origin_tree` — `tree_builder.py` cria N arquivos com tamanho e bytes
  controlados (padrão: 1.204 pequenos + 37 alteráveis + 12 obsoletos, para casar
  com os números do Marco 1 da spec).
- `degraded_fs` — `degraded_fs.py` injeta propriedades do destino: limite de
  arquivo (exFAT/FAT32), case-insensitivity, `ENOSPC` a partir de X bytes,
  `OSError(ENODEV)` após o item N (simula cabo puxado), `PermissionError` em
  caminho, `WinError 32`/errno 11 no `open`.
- `fixed_clock` — `Clock` fake: `now_iso` determinístico, `sleep` não dorme
  (registra quanto pediria), `monotonic_ms` avança por tabela.
- `mem_store` — `ManifestStore` em memória, para unitários de `core/`.
- `frozen_manifest` — manifesto SQLite pré-montado por SQL direto, para testar
  leitura/diff sem depender do executor.

## Casos de Teste

| ID | Origem | Tipo | Cenário | Resultado esperado |
|---|---|---|---|---|
| **T-01** | RF-03 / RN-12 / `FilterSet.is_included` | unit | Globs: `--include '*.jpg'` + `--exclude 'Fotos/2023/**'` com caminhos que casam um, outro, ambos e nenhum | `True` só para o que casa include e não casa exclude; sobreposição → exclude ganha; `case_sensitive=True/False` muda o resultado exatamente em `IMG.JPG` |
| **T-02** | RF-03 / `FilterSet.from_args` | unit | Lista fixa de sistema e temporários (`Thumbs.db`, `desktop.ini`, `~$doc.docx`, `a.tmp`, `x.bhd-tmp-12`, qualquer coisa sob `.bhd/`) varridos sem filtro do usuário | Todos com `is_included=False`, mesmo com `--include '*'`; glob inválido (`[`) levanta `UsageError` |
| **T-03** | RF-03 / RN-07 / NFR consumo / `Scanner.scan` | unit | Origem com 5.000 arquivos + 2 symlinks (um para pasta, um para fora da árvore), `follow_symlinks=False` | 5.000 gerados; `ScanStats.skipped_symlink == 2`; nenhum caminho resolvido para fora da origem; iteração não materializa lista (memória ~constante em `tracemalloc`) |
| **T-04** | CB-11 / `Scanner.scan` | unit | Subpasta que levanta `PermissionError` no `scandir` | Varredura continua nas outras subpastas; `ScanStats.errors == 1`; nenhum `RunError` com `severity='fatal'` |
| **T-05** | RF-04 / RN-01 / `Differ.classify` | unit | Tabela de 8 entradas: sem `entry`; `state='missing'`; stamp igual + hash igual; stamp igual + hash diferente; stamp diferente + hash igual; stamp diferente + hash diferente; stamp igual + `hash is None`; `rehash=True` | Ações esperadas: `COPY_NEW`, `COPY_CHANGED`, `SKIP_UNCHANGED`, `COPY_CHANGED`, `SKIP_UNCHANGED`, `COPY_CHANGED`, `NEED_HASH`, sempre hash. Motivo textual casa com o esperado (`'new'`, `'size-mtime-changed'`, …). Nunca retorna ação de deleção |
| **T-06** | RF-04 / CB-20 / `Planner.build` | unit | Manifesto com 1.204 novos / 37 alterados / 12 obsoletos; depois, dois `Root` com mesmo `dest_prefix` | `PlanSummary` com contagens exatas (5 categorias + bytes); itens ordenados por tamanho desc., desempate por caminho; caso duplicado levanta `ConfigError` citando os dois `source_path` |
| **T-07** | RF-07 / ADR-09 / NFR previsibilidade destrutiva | integration | `run --dry-run` (e `run --delete --dry-run`) sobre destino já com backup, comparando snapshot da árvore + hash do `manifest.db` antes/depois | Árvore idêntica, nenhum `*.bhd-tmp-*`, `manifest.db` byte a byte igual, nenhuma `Run` com `mode='run'` gravada; contagens do dry-run iguais às do `run` real do mesmo fixture |
| **T-08** | RF-12 / RF-16 / RF-11 / RN-02 | integration | `bhd doctor` em destino saudável; `bhd run` sem origem; `bhd run` com destino dentro da origem; `bhd --help` e `bhd run --help` | Doctor: 6 × `✔` e exit 0; sem origem: exit 10 com bloco de uso; destino dentro da origem: exit 20 e mensagem citando os dois caminhos; os dois `--help` listam exemplos e a tabela de 12 exit codes |
| **T-09** | RF-05 / RF-19 / RN-08 / `AtomicFileWriter.copy_atomic` | integration | Primeiro backup completo do `origin_tree` para `hd` (NTFS/exFAT simulado) | Todos os arquivos presentes com conteúdo idêntico (hash igual); árvore de pastas preservada; `mtime` igual em NTFS simulado e dentro de 2 s no exFAT simulado; nenhum temporário remanescente |
| **T-10** | RF-04 / RF-09 / NFR idempotência | integration | Rodar `run` duas vezes seguidas sem mudar nada; ler `runs` e `manifest_meta` | Segunda execução: `bytes_copied == 0`, `copied_new == 0`, `copied_changed == 0`, `mtime` do destino inalterado; `clean_shutdown == 1` e `integrity_check == 'ok'`; contagem de linhas em `files` igual nas duas execuções |
| **T-11** | RF-05 / RN-01 / `Executor.execute` | integration | Alterar 1 byte de 1 arquivo e "esvaziar" (`state='missing'`) 1 linha no manifesto sem mexer no destino | Os dois são re-copiados (`COPY_CHANGED`); os 1.240 restantes não são reescritos (mtime preservado); entradas atualizadas com `hash`/`copied_at` novos |
| **T-12** | CB-02 / `Executor._copy_one` | integration | Fixture que altera o arquivo **depois** do `Scanner.scan` e antes do `copy_atomic` | Conteúdo copiado é a versão nova (hash do destino == hash atual da origem); `verbose` registra `STALE_RESTAT`; nenhuma cópia inconsistente |
| **T-13** | CB-03 / `Executor.execute` | integration | Arquivo do plano removido da origem entre plano e cópia | `SKIPPED_VANISHED` no relatório, execução continua, exit 3, **nenhuma** deleção correspondente no destino mesmo com `--delete` |
| **T-14** | CB-09 / RN-04 / ADR-03 | integration | Destino populado com arquivos idênticos e diferentes, sem `.bhd/manifest.db` | Plano reporta "primeiro backup deste destino" com aviso; arquivos idênticos não são recopiados (ou recopiados com aviso, conforme política do `adopted`) e `manifest_meta.adopted == 1`; **0 deleções** |
| **T-15** | RF-08 / `Verifier.verify` | integration | Copiar com `--verify` e depois corromper 1 arquivo do destino no mesmo teste (fixture grava bytes errados após a cópia) | Com `--verify`: item marcado erro, `exit 40`, item **não** commitado como `present`; mesmo cenário sem `--verify`: exit 0 (documentando o trade-off de ADR-24) |
| **T-16** | CB-11 / RN-13 / `RunOutcome.worst_exit_code` | integration | 1 arquivo da origem sem permissão de leitura, restante normal | Execução completa; `ERROR_PERMISSION` com caminho no relatório; demais copiados; exit 3; `worst_exit_code()` retorna `PARTIAL` e nunca `OK` |
| **T-17** | RF-14 / RN-10 / `Executor.execute` | e2e | Processo real do `bhd` que sofre `SIGINT` no item 300 e depois é reexecutado | 300 itens commitados; nenhum `.bhd-tmp-*`; exit 60; `clean_shutdown == 0`; reexecução copia exatamente M−300 e termina com `clean_shutdown == 1` e um único bloco de resumo |
| **T-18** | RF-13 / CB-15 / `LockFile.acquire` | integration | Duas instâncias concorrentes no mesmo destino (segunda enquanto a primeira segura o lock) | Segunda: exit 21, mensagem com pid/host/hora; hash da árvore do destino e do `manifest.db` idênticos antes/depois da segunda |
| **T-19** | CB-15 / `LockFile.acquire` | unit | Lock com PID inexistente e host igual; depois lock com host diferente | Órfão: roubado com `W_LOCK_STOLEN` e execução prossegue; host diferente e PID vivo: exit 21 (não rouba lock de outra máquina) |
| **T-20** | CB-17 / RN-03 / `DeletePolicy` | integration | `run --delete` na primeira execução de um perfil (sem manifesto) com 12 arquivos "obsoletos" aparentes | 0 arquivos removidos, aviso explicando que `--delete` exige manifesto prévio, nenhuma linha em `deletions`, exit 0 |
| **T-21** | RF-06 / RN-11 / `Deletion` | integration | `run --delete` com manifesto existente e 12 obsoletos (incluindo 1 arquivo que o usuário criou à mão no destino) | 12 removidos, 12 linhas em `deletions` com tamanho/hash e `reason='obsolete'`; o relatório lista o que removeu; arquivos não-obsoletos intactos |
| **T-22** | RF-07 / RF-06 / ADR-21 | integration | `run --delete --dry-run` com obsoletos existentes | Seção de obsoletos listada (máx. 20 + "e mais N"); nenhum arquivo removido; nenhuma linha em `deletions` |
| **T-23** | RF-18 / NFR concorrência | integration | Mesmo fixture rodado com `--jobs 1` e `--jobs 4` em dois destinos limpos | Árvores idênticas (comparação de hash por caminho); conjuntos de linhas de `files` iguais; nenhum arquivo copiado duas vezes (instrumentação conta aberturas); manifesto íntegro nos dois |
| **T-24** | RN-13 / RF-12 / `RunOutcome` | unit | Tabela de pares de exit codes para `worst_exit_code` (incluindo 3 vs 0, 3 vs 30, 70 com tudo) | Ordem de gravidade de RN-13 respeitada em todos os pares; 0 só quando não há nenhum erro |
| **T-25** | ADR-26 / `RetryPolicy.run` / `classify_error` | unit | Operação que falha 2× e sucede na 3ª; operação que falha 3× com `OSError(ENODEV)`; `PermissionError`; `sqlite3.DatabaseError` | `sleep` pedido exatamente `[2, 8]` s no primeiro caso (clock fake); segunda levanta após 3 tentativas; `classify_error` mapeia ENODEV→30, errno 13→3, DatabaseError→50 e exceção desconhecida→70 |
| **T-26** | CB-04 / RN-06 / `SizeLimitPolicy` | integration | Destino com `max_file_size = 4 GiB − 1` (exFAT simulado) e 1 arquivo de 6 GiB + 20 pequenos | Item de 6 GiB → `ERROR_SIZE_LIMIT` com o limite na mensagem, **sem** bytes escritos; 20 pequenos copiados; exit 3; `doctor` avisa o limite antes |
| **T-27** | CB-05 / NFR compatibilidade de nomes / `NamePolicy` | integration | Origem com `README.md` e `readme.md`, destino case-insensitive | Colisão detectada no pré-voo com os dois caminhos listados; nenhum dos dois sobrescreve o outro; restante dos itens copiado; exit 3 |
| **T-28** | CB-01 / ADR-26 / NFR resiliência | integration | `degraded_fs` levanta `OSError(ENODEV)` no item k (cabo puxado) e mantém o erro | 3 tentativas com backoff; exit 30; `clean_shutdown == 0`; manifesto com os k−1 itens commitados; ao "reconectar" e reexecutar, apenas os restantes são copiados |
| **T-29** | CB-10 / NFR espaço | integration | Destino com `ENOSPC` a partir de 5 MiB | Temporário do item removido, `ERROR_NO_SPACE`, exit 31, manifesto íntegro com os itens anteriores; estimativa de bytes faltantes na mensagem; `free_bytes < pendente + 1%` também bloqueia no pré-voo (exit 20) |
| **T-30** | CB-08 / RN-09 / `RepairPolicy` | integration | `manifest.db` truncado no meio (corte de energia simulado) e depois `.bhd/` inteiro apagado com destino populado | Truncado: `integrity_check` falha → modo reparação, manifesto reconstruído a partir da varredura, **0 deleções**, aviso com contagem de adotados; `.bhd/` ausente com destino populado: comportamento de T-14 (adotado, sem deleção) |
| **T-31** | CB-06 / `NamePolicy` | integration | Arquivo `relatório:2026.pdf` destinado a exFAT | `ERROR_INVALID_NAME` com o caractere ofensor; nenhum arquivo criado com nome alterado/sanitizado; exit 3 |
| **T-32** | CB-12 / `RetryPolicy` | integration | Fixture que levanta `WinError 32`/errno 11 nas 3 primeiras aberturas de um arquivo e libera na 4ª tentativa; e um caso que nunca libera | Caso que libera: arquivo copiado com sucesso dentro dos retries curtos (0,5 s); caso que nunca libera: `SKIPPED_LOCKED`, execução continua, exit 3, e o item **não** é gravado como `present` (será re-tentado no próximo run) |
| **T-33** | CB-07 / NFR caminhos longos | integration | Caminho de destino com 300 caracteres em Windows sem long paths (fixture que simula `MAX_PATH`) | `E_PATH_TOO_LONG` citando o comprimento e a instrução de habilitação; nenhuma cópia truncada; exit 3 |
| **T-34** | RF-17 / ADR-13 / `JsonReporter.build_document` | integration | `run --json`, `run --json` com erro de item, `run --dry-run --json`, `status --json`, `doctor --json` | Em todos: `json.loads(stdout)` funciona (objeto único); chaves obrigatórias presentes; `errors[].code` casa `E_*`; **todos** os números iguais aos da saída humana do mesmo fixture; `plan[]` só em dry-run/status |
| **T-35** | NFR saída máquina-legível / ADR-13 | integration | `run --quiet` em execução com 1 erro de item; `run --json --quiet` (combinação inválida) | `--quiet`: `stdout` e `stderr` vazios, exit 3; combinação inválida: exit 10 com bloco de uso, nenhuma cópia feita |
| **T-36** | ADR-15 / `ProgressBar` | integration | Execução com `stderr` redirecionado para arquivo; e com `stderr` TTY simulado + `NO_COLOR=1` | Sem TTY: nenhum `\r`, nenhuma barra, nenhum ANSI no arquivo; com TTY e `NO_COLOR=1`: nenhuma sequência de escape, mas barra presente; `--verbose` gera uma linha por item |
| **T-37** | RF-10 / e2e agendado | e2e | `bhd run --profile fotos --json` com `stdin` fechado, sem TTY, ambiente mínimo, 2 perfis configurados | Completa sem ler `stdin`; exit 0; JSON válido no `stdout`; segunda chamada responde `nada a fazer` com `bytes_copied == 0` |
| **T-38** | RF-01 / RF-02 / `ConfigLoader.load` | integration | `init --name fotos --source A --dest B` duas vezes; depois `bhd.toml` malformado; depois perfil sobrescrito por flags | `init` idempotente (TOML válido, sem duplicatas); TOML malformado → exit 11 com arquivo/linha/coluna; flags (`--source`) sobrescrevem o valor do perfil no plano e no relatório |
| **T-39** | RF-15 / `status_cmd` | integration | `status` com manifesto atualizado e depois com 37 alterações pendentes | Nenhuma escrita no destino (árvore igual); contagens por categoria corretas; idade do último backup e espaço livre presentes; rodapé "nada foi copiado" |
| **T-40** | NFR observabilidade | integration | Execução com `--verbose` que gera 25 arquivos de log no destino (rotação) | Log criado em `.bhd/logs/bhd-<ts>.log`; uma linha por item com ação/caminho/bytes/ms; resumo cita o caminho; após 25 execuções existem exatamente 20 arquivos de log |
| **T-41** | CB-14 / `Planner.build` | integration | Origem vazia; e origem só com arquivos excluídos | Plano vazio, resumo "nada a fazer (0 arquivos)", exit 0, `Run` registrada com zeros; com `--delete` e manifesto anterior, os obsoletos aparecem na lista e (sem `--dry-run`) são removidos |
| **T-42** | NFR privacidade / seção 1 ("nada de IA") | integration | `monkeypatch` em `socket.socket` (e em `urllib`) levantando `AssertionError`; rodar `run`, `status`, `doctor` | Nenhum acesso a socket em nenhuma execução; nenhuma exceção de rede disparada; grep de `requests`/`openai`/`anthropic` no código-fonte retorna vazio |
| **T-43** | Seção 7 (tabela de dependências) / NFR dependências | integration | Análise por AST de `src/backuphd/core/**` e `src/backuphd/infra/**` | Nenhum `import os/shutil/sqlite3/pathlib` (nem transitivo via `infra`/`cli`) em `core/`; nenhum `import backuphd.cli` em `infra/`; nenhum import fora da stdlib em `core/`/`infra/` |
| **T-44** | NFR resiliência / RN-09 / ADR-32 | integration | Matriz de crash: (a) `kill -9` entre dois itens, (b) `manifest.db` truncado, (c) `.bhd/` apagado, (d) processo morto com `.bhd-tmp-*` no destino | (a) reexecução retoma e remove o temporário órfão com aviso; (b) modo reparação sem deleção; (c) adoção sem deleção; (d) `cleanup_temp_files` limpa e reporta; em nenhum caso existe arquivo final truncado |
| **T-45** | Modelagem de Dados — schema v1 | unit | Comparar colunas de `manifest_meta`, `roots`, `files`, `runs`, `run_errors`, `deletions` (via `PRAGMA table_info`) com os campos das dataclasses homônimas | Conjuntos de nomes e tipos equivalentes (após o mapa de tipos SQLite↔Python); nenhuma coluna sem campo e vice-versa |
| **T-46** | CB-16 / RN-05 / `ManifestStore.open` | integration | Manifesto com `schema_version` maior que o suportado; manifesto com `hash_algo` diferente do pedido | Schema maior → exit 50 citando as duas versões, nenhuma escrita, `manifest.db` intacto; `hash_algo` divergente → exige `--rebuild`, não deleta nada e re-hasheia tudo |
| **T-47** | CB-18 | integration | Origem e destino no mesmo volume (fixture com o mesmo caminho raiz) | Aviso emitido por `doctor` e por `run`; execução prossegue normalmente; exit 0 sem erro |
| **T-48** | CB-19 | integration | Dois arquivos com conteúdo idêntico (mesmo hash) em caminhos diferentes | Ambos copiados e ambos com linha em `files` (sem deduplicação em v1); nenhum arquivo ausente no destino |
| **T-49** | CB-13 | integration | `mtime` da origem no futuro (relógio adiantado) | Item copiado normalmente; `mtime` futuro registrado; nenhuma deleção disparada; execução exit 0; `--verbose` menciona o caso |
| **T-50** | NFR resiliência / RN-09 | unit | Fuzz leve do leitor de manifesto: `manifest_meta` sem chaves obrigatórias, `files.state` desconhecido, `rel_path` com `..`/barra invertida, `size` negativo, linha com `root_id` inexistente | Nenhum `Traceback` cru: cada entrada vira `ManifestError`/aviso tratado com caminho e motivo; `..` nunca resulta em escrita fora do destino |
| **T-51** | NFR desempenho / NFR manutenibilidade / NFR instalação | meta | Portões de qualidade: cobertura, lint, tipos, performance e instalação limpa | `core/` ≥ 85% e global ≥ 70%; `ruff check .` limpo; `mypy --strict src/backuphd/core` limpo; com 50.000 arquivos: `--dry-run` ≤ 90 s e segunda execução ≤ 60 s; `uv tool install .` + `bhd --version` em ambiente limpo |

## Ordem de Implementação

### Etapa 1 — Varredura, filtros e diff

**Casos:** T-01, T-02, T-03, T-04, T-05, T-24, T-25
**Depende de:** Etapas 1–2 de `backuphd-code-model.md` (nenhuma etapa de dados — usa `mem_store`).
**Pronto quando:** todos verdes só com `core/` + `infra/{clock,hashing,retry}.py`, sem tocar em disco de destino.

### Etapa 2 — Plano, dry-run e pré-voo

**Casos:** T-06, T-07, T-08, T-41, T-47, T-49
**Depende de:** Etapa 1 + Etapa 1 de `backuphd-data-model.md` (manifesto v1 leitura). Fecha o Marco 1 da spec.

### Etapa 3 — Cópia, incremental e verificação

**Casos:** T-09, T-10, T-11, T-12, T-13, T-14, T-15, T-16, T-30, T-45, T-48
**Depende de:** Etapa 2 + Etapa 2 de `backuphd-data-model.md` (escrita por item + `clean_shutdown`). Fecha o Marco 2.

### Etapa 4 — Retomada, lock, paralelismo e deleção

**Casos:** T-17, T-18, T-19, T-20, T-21, T-22, T-23
**Depende de:** Etapa 3 + Etapa 3 de `backuphd-data-model.md` (deleções e reconciliação). Fecha o Marco 3.

### Etapa 5 — Mídia real e degradação

**Casos:** T-26, T-27, T-28, T-29, T-31, T-32, T-33, T-44, T-46, T-50
**Depende de:** Etapa 4 + Etapa 4 de `backuphd-data-model.md` (corrupção, migração com backup). Fecha o Marco 4.

### Etapa 6 — Config, automação e apresentação

**Casos:** T-34, T-35, T-36, T-37, T-38, T-39, T-40
**Depende de:** Etapa 5 (Marco 5 da spec).

### Etapa 7 — Portões de release

**Casos:** T-42, T-43, T-51 (+ reexecução da suíte inteira em Windows e Linux)
**Depende de:** Etapas 1–6 (Marco 6 da spec).

### Cobertura por origem (verificação de rastreabilidade)

| Origem | Casos que a exercitam |
|---|---|
| RF-01 | T-38 |
| RF-02 | T-38 |
| RF-03 | T-01, T-02, T-03 |
| RF-04 | T-05, T-06, T-10 |
| RF-05 | T-09, T-11 |
| RF-06 | T-21, T-22 |
| RF-07 | T-07, T-22 |
| RF-08 | T-15 |
| RF-09 | T-10 |
| RF-10 | T-37 |
| RF-11 | T-08 |
| RF-12 | T-08, T-24 |
| RF-13 | T-18 |
| RF-14 | T-17 |
| RF-15 | T-39 |
| RF-16 | T-08 |
| RF-17 | T-34 |
| RF-18 | T-23 |
| RF-19 | T-09 |
| RN-01 | T-05, T-11 |
| RN-02 | T-08 |
| RN-03 | T-20, T-21 |
| RN-04 | T-14 |
| RN-05 | T-46 |
| RN-06 | T-26 |
| RN-07 | T-03 |
| RN-08 | T-09 |
| RN-09 | T-30, T-44, T-50 |
| RN-10 | T-17, T-44 |
| RN-11 | T-21 |
| RN-12 | T-01 |
| RN-13 | T-16, T-24 |
| CB-01 | T-28 |
| CB-02 | T-12 |
| CB-03 | T-13 |
| CB-04 | T-26 |
| CB-05 | T-27 |
| CB-06 | T-31 |
| CB-07 | T-33 |
| CB-08 | T-30 |
| CB-09 | T-14, T-30 |
| CB-10 | T-29 |
| CB-11 | T-04, T-16 |
| CB-12 | T-32 |
| CB-13 | T-49 |
| CB-14 | T-41 |
| CB-15 | T-18, T-19 |
| CB-16 | T-46 |
| CB-17 | T-20 |
| CB-18 | T-47 |
| CB-19 | T-48 |
| CB-20 | T-06 |
| NFR (idempotência, concorrência, espaço, nomes, caminhos longos, observabilidade, privacidade, resiliência, desempenho, dependências, instalação, manutenibilidade) | T-10, T-23, T-29, T-27, T-33, T-40, T-42, T-17, T-28, T-30, T-44, T-50, T-51, T-43, T-37 |
| `Differ.classify` / `FilterSet` / `Planner.build` / `Scanner.scan` / `Executor.execute` / `Verifier.verify` / `AtomicFileWriter` / `LockFile` / `RetryPolicy` / `RunOutcome.worst_exit_code` / `JsonReporter` / `ManifestStore` | T-05, T-01, T-06, T-03, T-11, T-15, T-09, T-18, T-25, T-24, T-34, T-45 |
