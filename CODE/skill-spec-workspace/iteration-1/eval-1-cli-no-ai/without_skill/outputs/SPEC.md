# Especificação — `hdbkup`

Ferramenta de linha de comando em Python para backup incremental de pastas
para um HD externo.

> **Status:** especificação (não implementada). Este documento é a fonte de
> verdade para a implementação subsequente.
> **Escopo explícito:** sem IA, sem nuvem, sem dependências de serviços externos.
> Apenas sistema de arquivos local.

---

## 1. Objetivo e não-objetivos

### 1.1 Objetivo

Copiar o conteúdo de uma ou mais pastas de origem para uma pasta de destino
(tipicamente em um HD externo), de forma **incremental**: apenas arquivos novos
ou modificados desde a última execução são copiados.

### 1.2 Não-objetivos

- Não faz sincronização bidirecional.
- Não faz backup para nuvem / rede / S3.
- Não faz deduplicação por bloco, compressão ou criptografia (podem virar
  trabalho futuro, fora desta spec).
- Não substitui uma ferramenta de snapshot com versionamento (Time Machine,
  restic, borg) — o destino mantém uma **cópia espelhada do último estado**.
- Não usa IA de forma alguma.

---

## 2. Glossário

| Termo | Significado |
|---|---|
| **Origem** (`source`) | Pasta local a ser copiada. |
| **Destino** (`dest`) | Raiz no HD externo onde os backups são gravados. |
| **Job** | Uma configuração de backup origem→destino. |
| **Manifest** | Arquivo JSON por job que registra o estado da última cópia. |
| **Incremental** | Só copia o que mudou desde o último manifest. |
| **Espelho** | O destino fica igual à origem (arquivos removidos na origem podem ser removidos no destino). |
| **Dry-run** | Simula sem escrever nada. |

---

## 3. Requisitos funcionais

### RF-1 — Comando principal

```
hdbkup [OPÇÕES] COMANDO [ARGS]
```

Comandos:

| Comando | Descrição |
|---|---|
| `run` | Executa o backup de um ou mais jobs. |
| `init` | Cria o arquivo de configuração do job (opcional; `run` cria sozinho). |
| `status` | Mostra o estado do último backup de um job (data, nº de arquivos, tamanho). |
| `verify` | Compara origem e destino sem copiar; relata divergências. |
| `list` | Lista jobs configurados. |

### RF-2 — Seleção de origem e destino (`run`)

- Aceita **múltiplas origens** por job.
- `--dest` é obrigatório.
- Destino é uma pasta raiz; cada job grava em `<dest>/<job-name>/`.

```
hdbkup run --dest E:\backup --job fotos C:\Users\me\Pictures D:\fotos
hdbkup run --dest E:\backup --job docs --include "*.pdf" --exclude "*.tmp" C:\Docs
```

### RF-3 — Incrementalidade

Para cada arquivo, só copia se:

1. Não existe no destino (arquivo novo), **ou**
2. `mtime` ou `size` mudou em relação ao registrado no manifest (modificado), **ou**
3. `--force` foi passado.

O manifest é atualizado ao final do job com sucesso.

### RF-4 — Verificação de integridade

- Por padrão, compara `size` + `mtime` (rápido).
- Com `--checksum`, compara hash (`sha256`) para decidir se copia. Mais lento,
  mais confiável.
- Após copiar, valida sempre o tamanho copiado; com `--checksum`, valida o hash
  origem vs. destino.

### RF-5 — Modo espelho (opcional, opt-in)

- `--delete`: remove do destino arquivos/pastas que não existem mais na origem
  (dentro do escopo do job). **Nunca** apaga fora de `<dest>/<job-name>/`.
- Sem `--delete`, o destino é aditivo (arquivos removidos na origem permanecem).

### RF-6 — Filtros

- `--include GLOB` (repetível): só inclui caminhos que casam.
- `--exclude GLOB` (repetível): exclui caminhos que casam.
- Semântica: compara com o caminho **relativo ao source**.
- `--exclude` vence `--include` em caso de conflito.
- Suporte a um arquivo `--exclude-from FILE` (um padrão por linha, `#` = comentário).

### RF-7 — Preservação

- Copia conteúdo e, quando possível, `mtime` e permissões.
- Preserva estrutura relativa de diretórios (nunca achata).

### RF-8 — Dry-run

- `--dry-run` imprime todas as operações (copiar/pular/remover) sem tocar no
  destino e sem atualizar o manifest.

### RF-9 — Detecção de HD ausente

- Antes de `run`, valida que `--dest` existe e é gravável.
- Aborta com erro claro se não existir ou estiver somente leitura.
- `--create-dest` cria a árvore de destino se faltar.

### RF-10 — Manifest

- Localização: `<dest>/<job-name>/.hdbkup/manifest.json`.
- Contém: versão do formato, data da última execução, origem(es) absolutas,
  e mapa `caminho_relativo -> {size, mtime, sha256?}`.
- Ao final de `run` bem-sucedido, é escrito **atomicamente** (temp + rename).

---

## 4. Requisitos não funcionais

### RNF-1 — Linguagem e dependências

- Python **3.10+**.
- **Somente biblioteca padrão** (`os`, `shutil`, `hashlib`, `argparse`, `json`,
  `pathlib`, `datetime`, `fnmatch`, `concurrent.futures`, `logging`).
- Sem pacotes de terceiros, sem IA, sem chamadas de rede.

### RNF-2 — Portabilidade

- Alvo primário: Windows (onde o HD externo costuma aparecer como `E:\`).
- Deve também funcionar em Linux/macOS.

### RNF-3 — Segurança de dados

- Nunca apaga nada fora de `<dest>/<job-name>/`.
- Escrita atômica do manifest.
- Se a cópia de um arquivo falhar, registra o erro, continua com os demais e
  retorna código de saída não-zero ao final.
- Não segue links simbólicos por padrão; `--follow-symlinks` habilita.

### RNF-4 — Desempenho

- Deve conseguir processar dezenas de milhares de arquivos.
- `--jobs N` (padrão 4) paraleliza a cópia com `ThreadPoolExecutor` (I/O bound).
- Varredura de origem é sequencial; cópia é paralela.

### RNF-5 — Logging

- `-v/--verbose` (repetível) e `-q/--quiet`.
- `--log-file PATH` escreve log em arquivo.
- Padrão: resumo no stdout; erros no stderr.

### RNF-6 — Códigos de saída

| Código | Significado |
|---|---|
| 0 | Sucesso total. |
| 1 | Sucesso com avisos (alguns arquivos falharam/pulados por erro). |
| 2 | Erro de uso (argumentos inválidos). |
| 3 | Destino inacessível. |
| 4 | Erro fatal inesperado. |

---

## 5. Modelo de dados

### 5.1 Configuração de job (`jobs.json`)

Local padrão: `%APPDATA%/hdbkup/jobs.json` (Windows) ou
`~/.config/hdbkup/jobs.json` (Unix). Sobrescrevível com `--config`.

```json
{
  "version": 1,
  "jobs": {
    "docs": {
      "sources": ["C:\\Docs"],
      "include": ["*.pdf", "*.docx"],
      "exclude": ["~$*", "*.tmp"],
      "delete": false,
      "checksum": false
    }
  }
}
```

### 5.2 Manifest (`<dest>/<job>/.hdbkup/manifest.json`)

```json
{
  "version": 1,
  "job": "docs",
  "last_run": "2026-10-16T14:32:00Z",
  "sources": ["C:\\Docs"],
  "files": {
    "relatorio/2026.pdf": {
      "size": 204810,
      "mtime": 1760620800.0,
      "sha256": "ab12…"
    }
  }
}
```

- `sha256` só é gravado quando `--checksum` está ativo.
- Caminhos usam `/` como separador, sempre relativos à raiz da origem.

---

## 6. Interface de linha de comando (detalhada)

```
hdbkup run [opções] SOURCE [SOURCE ...]
  --dest PATH            (obrigatório) raiz no HD externo
  --job NAME             (padrão: "default")
  --include GLOB         (repetível)
  --exclude GLOB         (repetível)
  --exclude-from FILE
  --delete               espelha remoções
  --checksum             usa sha256 para decidir/copiar/validar
  --force                recopia tudo do job
  --dry-run              simula, não escreve
  --jobs N               paralelismo de cópia (padrão 4)
  --follow-symlinks
  --create-dest
  -v/--verbose, -q/--quiet
  --log-file PATH

hdbkup status --dest PATH [--job NAME]
hdbkup verify --dest PATH [--job NAME]
hdbkup list
hdbkup init --job NAME --dest PATH SOURCE [SOURCE ...]
```

### Saída de exemplo (`run`)

```
Job: docs   Destino: E:\backup\docs
Origem: C:\Docs
  Varredura: 1.204 arquivos (38,2 MB)
  Copiados:    17 (2,1 MB)   | Pulados: 1.187
  Removidos:    0
  Erros:        0
Duração: 3,4 s   Manifest atualizado: E:\backup\docs\.hdbkup\manifest.json
```

---

## 7. Fluxo de execução de `run`

1. Parse de argumentos; valida `--dest` (existe/gravável) ou cria com `--create-dest`.
2. Carrega config do job (se existir) e mescla com flags da CLI (CLI vence).
3. Carrega manifest do job, se existir.
4. Varre cada origem, aplicando filtros; monta conjunto de arquivos-alvo
   `rel_path -> (abs_path, size, mtime)`.
5. Decide ação por arquivo: `novo` / `modificado` / `igual` (ou `forçar`).
6. Se `--delete`: calcula itens no destino ausentes na origem (no escopo do job).
7. Executa ações (paralelo para cópias) respeitando `--dry-run`.
8. Valida cópias (tamanho; e hash com `--checksum`).
9. Atualiza manifest atomicamente.
10. Imprime resumo; define código de saída.

---

## 8. Estrutura de código sugerida

```
hdbkup/
  __init__.py
  __main__.py        # entry point: python -m hdbkup
  cli.py             # argparse, parsing, dispatch
  config.py          # load/save jobs.json
  manifest.py        # load/save/merge manifest, atomic write
  scanner.py         # varredura + filtros include/exclude
  planner.py         # decide ação por arquivo; cálculo de remoções
  copier.py          # cópia paralela, verificação, preservação de mtime
  hashing.py         # sha256 helpers
  report.py          # formatação do resumo
  errors.py          # exceções e códigos de saída
tests/
  test_scanner.py
  test_planner.py
  test_copier.py
  test_manifest.py
  test_cli.py
pyproject.toml       # entry point console_scripts: hdbkup = hdbkup.cli:main
README.md
```

### Contratos de módulos (assinaturas)

```python
# scanner.py
def scan(sources: list[Path], *, include, exclude,
         follow_symlinks: bool) -> dict[str, FileInfo]: ...

# planner.py
def plan(current: dict[str, FileInfo],
         previous: dict[str, FileInfo],
         force: bool, checksum: bool) -> Plan: ...

# copier.py
def apply(plan: Plan, dest: Path, *, delete: bool, dry_run: bool,
          workers: int, checksum: bool) -> Result: ...
```

---

## 9. Estratégia de testes

- **Unitários:** scanner (filtros/globs), planner (novo/modificado/igual),
  manifest (round-trip, escrita atômica), hashing.
- **Integração:** cria árvore temporária, roda `run` duas vezes, confirma que a
  2ª execução não copiou nada; altera um arquivo e confirma cópia só dele;
  testa `--delete`, `--dry-run`, `--checksum`, `--force`.
- **Casos de borda:** nomes Unicode, caminhos longos (>260 no Windows),
  arquivos vazios, permissões negadas, origem inexistente, destino somente
  leitura, colisão de nome entre origens.
- **Fixtures:** `tmp_path` do pytest; HD externo simulado por pasta temporária.

---

## 10. Riscos e decisões em aberto

| Item | Decisão atual |
|---|---|
| Detecção de HD por label/serial (ex.: `E:\` muda) | Fora do escopo; usuário informa `--dest`. |
| Versionamento/snapshots (histórico) | Fora do escopo; destino é espelho. |
| Criptografia / compressão | Fora do escopo. |
| Detecção de mudança por `mtime` pode falhar em alguns FS | Mitigado por `--checksum`. |
| Concorrência escrevendo no mesmo destino | Um job por vez; lock simples por arquivo de lock. |

---

## 11. Critérios de aceitação

1. `hdbkup run --dest D --job j SRC` copia SRC para `D/j/` preservando a árvore.
2. Rodar de novo sem mudanças → 0 arquivos copiados.
3. Modificar 1 arquivo → apenas ele é copiado.
4. `--dry-run` não altera destino nem manifest.
5. `--checksum` detecta mudança mesmo com `mtime`/`size` iguais.
6. `--delete` remove do destino somente dentro de `D/j/`.
7. Manifest escrito atomicamente e sobrevive a interrupção.
8. Códigos de saída conforme tabela da seção 4.
9. Funciona 100% com a stdlib do Python 3.10+.
