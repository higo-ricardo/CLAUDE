# Plano de Testes — Backup Incremental

Ferramentas: `pytest`, `pytest-cov`, `click.testing.CliRunner`. Todo caso roda sobre pastas temporárias (`tmp_path`), nunca sobre dados reais. O `IndexRepository` é substituído por `MemoryIndex` nos testes de `core`; os testes de `index/` usam SQLite real em `tmp_path`. Cobertura mínima alvo: 85% em `core/` e `index/`.

## Casos de Teste

| ID | Origem | Tipo | Cenário | Resultado esperado |
|---|---|---|---|---|
| **T-01** | RF-01 / `run_backup` | integration | Primeira execução copia árvore nova para destino vazio | Todos os arquivos presentes no destino; resumo `copiados=N, erros=0`; exit code `0` |
| **T-02** | RF-01 / RF-04 | integration | Segunda execução sem mudanças na origem | `copiados=0`, `ignorados=N`; nenhum mtime alterado no destino |
| **T-03** | RF-03 / `Copier.copy_one` | unit | Cópia de arquivo comum | Conteúdo idêntico e `mtime` preservado no destino |
| **T-04** | RF-02 | integration | `--src A --src B --dst D` com duas origens | Estruturas relativas de A e B preservadas sob D; uma linha de índice por arquivo |
| **T-05** | RN-04 / `Scanner.scan` | unit | Origem contém `.backup-index.sqlite` e `.tmp-x` | Esses arquivos **não** aparecem no `scan` |
| **T-06** | RF-01 / `Planner.plan` | unit | Arquivo existe no índice com `(size, mtime_ns)` iguais | Classificado como `SKIP`, sem I/O de destino |
| **T-07** | RN-03 / `Planner.plan` | unit | `size` igual, `mtime_ns` diferente | Classificado como `COPY` |
| **T-08** | RF-07 / `Planner.plan` | unit | `size` e `mtime_ns` iguais, conteúdo diferente, com `use_checksum=True` | Classificado como `COPY` (hash diverge) |
| **T-09** | RN-05 / `SqliteIndex.finish_run` | unit | Execução termina com `errored=3` | `status` gravado como `partial`, nunca `ok` |
| **T-10** | RF-05 / Caso de Borda "dry-run não altera nada" | integration | `run --dry-run` sobre origem com mudanças | Nenhum arquivo criado/alterado no destino e índice inalterado |
| **T-11** | RF-06 / Caso de Borda "exclusão por glob" | integration | `--exclude "*.tmp"` com arquivos `.tmp` na origem | `.tmp` não copiado, não indexado e contado em `ignorados` |
| **T-12** | NFR `--json` / RF-04 | integration | `run --json` | Saída é JSON válido com `copiados/ignorados/erros/bytes`; stderr sem ruído |
| **T-13** | NFR `exit code` / Caso de Borda "sem espaço" | integration | Destino sem espaço (mock de `OSError(28)`) | Exit code `3`; arquivo temporário removido; nenhuma linha nova no índice |
| **T-14** | NFR `exit code` / Caso de Borda "permissão negada" | integration | Um arquivo da origem sem permissão de leitura | Exit code `2`; demais arquivos copiados; erro registrado no resumo |
| **T-15** | Caso de Borda "arquivo alterado durante a cópia" | unit | `mtime` muda entre `scan` e leitura | `copy_one` retorna `ok=False`; execução continua nos demais |
| **T-16** | Caso de Borda "duas instâncias" / `acquire_lock` | integration | Duas execuções concorrentes sobre o mesmo destino | A segunda aborta com exit code `1`; índice íntegro |
| **T-17** | Caso de Borda "origem vazia" | integration | Origem existe e está vazia | `copiados=0`, exit code `0` |
| **T-18** | Caso de Borda "origem inexistente" | integration | `--src` aponta para caminho inexistente | Aborta antes de escrever, exit code `3`, mensagem clara |
| **T-19** | RN-01 | integration | `--dst` igual a `--src` (ou dentro) | Aborta com exit code `1` antes de qualquer escrita |
| **T-20** | RN-02 / RF-08 / Caso de Borda "delete" | integration | Arquivo removido da origem, sem e com `--delete` | Sem a flag: arquivo permanece no destino. Com a flag: removido do destino e do índice |
| **T-21** | RF-09 / `verify` | integration | Destino adulterado (arquivo alterado à mão) | `verify --checksum` lista a divergência e retorna exit code `1` |
| **T-22** | Caso de Borda "symlink" / `Scanner.scan` | unit | Origem contém symlink para fora da raiz | Link ignorado, contado como ignorado; nada copiado fora da raiz |
| **T-23** | Caso de Borda "caminho longo/Unicode" | integration | Arquivo com nome Unicode, espaços e caminho > 260 chars | Copiado corretamente (prefixo `\\?\` no Windows) |
| **T-24** | Caso de Borda "índice corrompido" / migração | unit | `.backup-index.sqlite` truncado ao meio | Renomeado para `.corrupt-<ts>` e recriado vazio; execução seguinte reconstrói o índice |
| **T-25** | RF-10 | integration | `run --help`, `verify --help` | Cada um lista todas as opções e ≥1 exemplo; exit code `0` |

## Ordem de Implementação

### Etapa 1 — Modelos, scanner e cópia básica
**Casos:** T-03, T-05, T-22, T-23.
**Depende de:** Etapa 1 do `backup-incremental-code-model.md` (modelos/scanner).

### Etapa 2 — Fluxo ponta a ponta sem índice
**Casos:** T-01, T-04, T-17, T-18, T-19.
**Depende de:** Etapa 2 do `backup-incremental-code-model.md`.

### Etapa 3 — Índice e incrementalidade
**Casos:** T-02, T-06, T-07, T-09, T-24.
**Depende de:** Etapa 3 do `backup-incremental-code-model.md` e Etapa 2 do `backup-incremental-data-model.md`.

### Etapa 4 — Robustez e interface
**Casos:** T-10, T-11, T-12, T-13, T-14, T-15, T-16, T-20, T-25.
**Depende de:** Etapa 4 do `backup-incremental-code-model.md`.

### Etapa 5 — Checksum e verificação
**Casos:** T-08, T-21.
**Depende de:** Etapa 5 do `backup-incremental-code-model.md`.
