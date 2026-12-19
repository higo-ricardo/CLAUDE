# Plano de Testes — bkinc

Autoexecutável. Toda linha tem **Origem** rastreável a um RF/NFR, uma Regra de
Negócio, um Caso de Borda (Seção 5 da spec) ou um método de contrato
não-trivial (`<slug>-code-model.md`). Todo Caso de Borda tem ≥ 1 caso; todo
método central com decisão/validação tem ≥ 1 caso. Sem teste de getter trivial.

Ferramenta: **pytest** (ADR-17). Camadas: `unit` (núcleo com fakes em memória —
sem disco, sem `sqlite3`), `integration` (adaptadores reais contra `tmp_path`,
SQLite real) e `e2e` (binário via `subprocess`). Nenhum teste usa caminho fixo
do sistema (ADR-19).

---

## Casos de Teste

| ID | Origem | Tipo | Cenário | Resultado esperado |
|---|---|---|---|---|
| **T-01** | RF-12 | e2e | `bkinc --help`, `bkinc backup --help`, `bkinc restore --help` | exit 0; cada help traz bloco `Exemplos:` com ≥ 1 linha começando por `bkinc` |
| **T-02** | RF-13 / NFR Instalação | e2e | `bkinc --version` | exit 0; stdout casa `^bkinc \d+\.\d+\.\d+` |
| **T-03** | RF-14 | e2e | subcomando executado com `stdin` fechado (`NUL`/`/dev/null`) | nunca lê stdin; termina com exit code conhecido e sem travar |
| **T-04** | RF-01 / `SourceScanner.scan` | integration | origem com árvore conhecida → backup | `data/<source_id>/` reproduz a árvore; cada arquivo byte a byte igual (`hash_file` bate) |
| **T-05** | RF-18 / `LocalFileSystem.copy_atomic` | integration | copiar arquivo preservando metadados | mtime do destino == mtime da origem (≤1 s); no POSIX, modo também igual |
| **T-06** | Caso de Borda "zero arquivos" / RF-01 | integration | origem vazia | exit **0**; `copied=0`; snapshot vazio registrado; sem erro |
| **T-07** | Caso de Borda ".bkinc na origem" / RN-04 | unit | origem contém `.bkinc/` | `.bkinc/` não aparece no scan nem no relatório; não é copiado |
| **T-08** | RN-03 / `copy_atomic` | integration | matar processo no meio da cópia de arquivo grande | nenhum arquivo final parcial; existe só `*.bkinc-tmp-*` (varrido na próxima run) |
| **T-09** | RN-05 / RF-02 | integration | backup duas vezes sem mudanças | 2ª run: `copied=0`, `skipped=N`, exit 0 |
| **T-10** | RN-09 / RF-03 | integration | duas origens com `x.txt` de conteúdos diferentes | dois arquivos em `data/<idA>/x.txt` e `data/<idB>/x.txt`, ambos íntegros |
| **T-11** | RF-06 / RN-02 / `DeltaPlanner.plan` | unit | arquivo muda de tamanho | `plan` classifica como `modified` → copiado |
| **T-12** | RF-06 / `DeltaPlanner.plan` | unit | conteúdo muda, **mesmo size e mesmo mtime** | sem `verify_hash` → `skipped`; com `verify_hash` → `modified` |
| **T-13** | NFR Idempotência / `DeltaPlanner.plan` | unit | mesma entrada duas vezes | 2ª vez: `to_copy` vazio, `to_delete` vazio |
| **T-14** | RF-06 / `hashing.hash_file` | unit | hash de arquivo > 256 MiB | retorna hex determinístico; é chamado em streaming (pico de memória < 100 MB) |
| **T-15** | RF-17 / `paths.canonicalize` | unit | `./Fotos/`, `Fotos`, caminho com `..`, e forma com separador trocado | todos canonicalizam para o mesmo valor |
| **T-16** | RN-08 / RF-17 / `paths.source_id` | unit | mesmo caminho canônico + hostname, chamadas repetidas | `source_id` idêntico nas duas chamadas e entre execuções |
| **T-17** | Caso de Borda "origem não existe" / RF-19 | e2e | `backup ./nao-existe` | exit **3**; mensagem nomeia o caminho; nada escrito no destino |
| **T-18** | Caso de Borda "destino não montado" | integration | `--dest` para raiz inexistente | exit **4**; mensagem sugere verificar a unidade |
| **T-19** | Caso de Borda "destino somente leitura" / `DestinationGuard.validate` | unit+integration | destino sem permissão de escrita | exit **4**; `.bkinc/` não é criado |
| **T-20** | Caso de Borda "dest dentro/igual origem" / `DestinationGuard.validate` | unit | `--dest` dentro de uma origem e `--dest` == origem | levanta `UsageError` (exit **2**); nenhuma escrita |
| **T-21** | Caso de Borda "origem raiz de volume" | e2e | `backup /` sem `--allow-root-source` | exit **2**; com a flag, prossegue (com aviso) |
| **T-22** | Caso de Borda "path > 260 no Windows" / NFR Portabilidade | integration (win) | origem com caminho de 300 chars | arquivo copiado via `\\?\`; sem `PATH_TOO_LONG` |
| **T-23** | Caso de Borda "não-UTF8 (Windows)" / NFR Portabilidade | integration (win) | nome de arquivo com surrogate | cópia íntegra; catálogo registra com `surrogateescape`; sem corrupção |
| **T-24** | Caso de Borda "muda entre scan e cópia" / `BackupEngine.run` | integration | arquivo cresce após o scan | marcado `skipped_changing`; run não aborta; contadores coerentes |
| **T-25** | Caso de Borda "desaparece entre scan e cópia" | integration | arquivo removido após o scan | tratado como `deleted`; `deleted+=1`; run continua |
| **T-26** | Caso de Borda "arquivo em uso" | integration (win) | arquivo com handle exclusivo | retry (3×); persistindo → `failed`; exit **5**; demais arquivos copiados |
| **T-27** | Caso de Borda "disco enche na cópia" / RN-12 | integration | espaço livre cai abaixo do delta durante a cópia | aborta, remove temporário, `status='partial'`, exit **8**; catálogo não comita o não confirmado |
| **T-28** | RF-21 / RN-12 | integration | delta > espaço livre − margem 5% | mensagem `espaço insuficiente` e exit **8** **antes** de copiar o 1º byte |
| **T-29** | Caso de Borda "arquivo > 4 GB em FAT32" | integration | destino exFAT/FAT32 com limite de tamanho | `failed` com motivo `destino_não_suporta_tamanho`; exit **5**; não tenta copiar os 4 GB inteiros |
| **T-30** | Caso de Borda "case-only diff entre origens" | integration | origem A tem `README.txt`, origem B tem `readme.txt` | não colidem (separadas por `source_id`); ambos presentes |
| **T-31** | Caso de Borda "Ctrl+C" / `BackupEngine.run` | integration | `KeyboardInterrupt` no meio do run | `status='interrupted'` (nunca `ok`); temporários removidos; lock liberado; exit **130** |
| **T-32** | Caso de Borda "SIGKILL/quedra" / `FileLock.is_stale` | integration | lock com PID inexistente | `is_stale()==True`; próxima run assume com aviso e varre `*.bkinc-tmp-*` |
| **T-33** | Caso de Borda "lock ativo vivo" / RF-20 | e2e | dois `backup` simultâneos no mesmo destino | 2º: exit **6**; mensagem com PID e hostname do detentor |
| **T-34** | Caso de Borda "catalog ausente, data populado" | integration | apagar `catalog.db`, rodar `backup` | sem `--rebuild-index` → exit **9** com instrução `init --rebuild`; com a flag → reindexa |
| **T-35** | Caso de Borda "catalog corrompido" | integration | gravar lixo em `catalog.db` | exit **9**; preserva `catalog.db.corrupt-<ts>`; **não** apaga `data/` |
| **T-36** | Caso de Borda "schema futuro" / NFR Compat. de dados | unit | `meta.schema_version` > `SCHEMA_VERSION` | `CatalogError` (exit **9**); nenhuma escrita; mensagem "atualize o bkinc" |
| **T-37** | RF-04 / `IgnoreRules.excludes` | unit | `--exclude '*.iso'`, `--exclude '*/node_modules/*'` | casa arquivo em qualquer nível e subárvore inteira; case-insensível no Windows |
| **T-38** | Caso de Borda "exclude tudo" | e2e | padrão que exclui todos os arquivos | exit **0**; `copied=0`; **aviso** de que todos foram excluídos |
| **T-39** | RF-07 / RN-06 | integration | arquivo apagado na origem, sem `--delete` | permanece no destino; catálogo marca `state='deleted'`; relatório `deleted=0` |
| **T-40** | RF-07 | integration | mesmo cenário com `--delete` | arquivo some de `data/`; `deleted=1` no relatório |
| **T-41** | Caso de Borda "--delete em origem nova" | integration | `--delete` na 1ª run de uma origem | nada é deletado (não há snapshot anterior da mesma origem) |
| **T-42** | RF-11 / `Verifier.verify` | integration | 1 byte alterado em `data/` | `verify` aponta o caminho divergente; exit **7** |
| **T-43** | RF-11 / `Verifier.verify` | integration | destino íntegro | lista de divergências vazia; exit 0 |
| **T-44** | RF-09 / `Restorer.restore` | integration | `restore` com `--path '*.jpg'` | só `.jpg` restaurados; árvore e mtime recriados; nº de arquivos retornado confere |
| **T-45** | RN-13 / NFR Recuperabilidade | integration | `catalog.db` perdido + `init --rebuild` | contagem de arquivos por origem restaurada varrendo `data/`; arquivos intactos |
| **T-46** | RF-10 / ADR-2 | e2e | `status` em destino recém-inicializado | imprime "nenhum snapshot"; exit 0 |
| **T-47** | RF-16 | integration | após 3 runs, `status --runs` | 3 entradas com timestamp, duração e contadores |
| **T-48** | RF-15 / `JsonReporter` | e2e | `backup --json` | stdout é **um** objeto `json.loads` válido com `status` e `sources[].copied` |
| **T-49** | RF-15 / Seção 6 (`--json` em erro) | e2e | `backup --json` com origem inexistente | stdout ainda é JSON válido, com `status="error"` e `exit_code=3` |
| **T-50** | Caso de Borda "--json + --quiet" | e2e | `backup --json --quiet` | exit **2**; mensagem de conflito explícita |
| **T-51** | RF-05 | e2e | `backup --dry-run` numa origem nova | relatório mostra `to_copy`; nenhum arquivo criado/alterado sob o destino (comparação de snapshot de diretório) |
| **T-52** | NFR Observabilidade | e2e | `backup --json`, com `stdout` redirecionado | arquivo contém JSON válido; barra de progresso só em `stderr` |
| **T-53** | NFR Acoplamento / ADR-9 | integration | inspeção de imports de `src/bkinc/core/` | falha se `core` importar `argparse`, `sqlite3`, `bkinc.cli` ou `bkinc.adapters` |
| **T-54** | NFR Privacidade | integration | rodar com rede indisponível + `grep` de `socket/urllib/requests/http` em `src/` | execução passa; nenhuma ocorrência de rede no código |
| **T-55** | NFR Resiliência | integration | lote com 1 arquivo sem permissão de leitura | copia os demais; `failed=1`; exit **5** |
| **T-56** | NFR Performance / `SourceScanner.scan` | integration | origem com 200k arquivos pequenos | RSS do processo < 250 MB (scan lazy, sem materializar lista) |
| **T-57** | NFR Idempotência / RF-02 | integration | rodar `backup` idêntico 2× | 2ª run `copied=0, failed=0`; nº de linhas em `files` inalterado |
| **T-58** | Caso de Borda "socket/pipe/device" / RN-11 | unit | origem com FIFO/socket | `kind='special'`, pulado, não é `failed`; aparece em `--verbose` |
| **T-59** | Caso de Borda "symlink para fora" / RN-11 / `SourceScanner.scan` | integration | symlink apontando para fora da origem | não seguido por padrão: destino não contém o alvo; `--follow-symlinks` com ciclo termina com erro claro (sem loop) |
| **T-60** | Caso de Borda "hash diverge pós-cópia" / `hashing.hash_file` | integration | forçar divergência com `--verify-hash` | retry 1×; persistindo → `failed`; exit **7**; entrada **não** fica `ok` no catálogo |
| **T-61** | Caso de Borda "mtime futuro/antigo" | unit | arquivo com mtime futuro e com mtime anterior a 1970 | registrado como está (sem clamp); não dispara recópia infinita; aviso em `--verbose` |
| **T-62** | Caso de Borda "hardlink" | integration | origem com dois nomes para o mesmo inode | copiado como arquivo regular; log verbose registra `nlink>1` |
| **T-63** | NFR Instalação / ADR-4 | e2e | `pip install .` em venv limpo, offline | instala sem baixar pacote de terceiros; `bkinc --version` funciona offline |

---

## Ordem de Implementação

### Etapa 1 — Contrato de CLI e argumentos
**Casos:** T-01, T-02, T-03.
**Depende de:** Etapa 1 de `<slug>-code-model.md` (Marco 1 — CLI nua).

### Etapa 2 — Scan, paths, hash e política de exclusão
**Casos:** T-07, T-14, T-15, T-16, T-22, T-23, T-37, T-58, T-59, T-61, T-62, T-56.
**Depende de:** Etapa 2 de `<slug>-code-model.md` (scanner/FS/hash/paths).

### Etapa 3 — Engenharia de delta e cópia
**Casos:** T-04, T-05, T-06, T-08, T-09, T-10, T-11, T-12, T-13, T-24, T-25, T-30, T-57.
**Depende de:** Etapa 3 de `<slug>-code-model.md` + Etapas 1–2 de `<slug>-data-model.md` (catálogo precisa existir).

### Etapa 4 — Segurança operacional e códigos de saída
**Casos:** T-17, T-18, T-19, T-20, T-21, T-26, T-27, T-28, T-29, T-31, T-32, T-33, T-34, T-35, T-36, T-50, T-55, T-53, T-54.
**Depende de:** Etapa 4 de `<slug>-code-model.md` + Etapa 2 de `<slug>-data-model.md`.

### Etapa 5 — Auditoria e recuperação
**Casos:** T-39, T-40, T-41, T-42, T-43, T-44, T-45, T-46, T-47, T-60.
**Depende de:** Etapa 5 de `<slug>-code-model.md` + Etapa 3 de `<slug>-data-model.md` (rebuild/verify).

### Etapa 6 — Modo máquina e distribuição
**Casos:** T-48, T-49, T-51, T-52, T-63, T-38.
**Depende de:** Etapa 6 de `<slug>-code-model.md`.
