# Design e UX — BackupHD

Plano autoexecutável da **interface de terminal** do `bhd`: quem implementar só
este arquivo constrói toda a experiência de linha de comando sem reler a spec.
Não há GUI, janela, webview nem cor como informação: a interface é texto, e o
texto é o produto.

## Princípios de estilo

1. **Diga o que vai acontecer antes de acontecer.** Nenhuma operação destrutiva
   ou demorada sem uma linha de plano revisável (`--dry-run` mostra os mesmos
   números do run real — é a mesma fase de planejamento, ADR-09).
2. **Conservador por padrão.** A saída nunca promete mais do que foi feito: "0
   removidos (--delete desligado)" em vez de silêncio.
3. **Cor é reforço, nunca informação.** `✔`/`✖`/`!` e palavras carregam o
   significado; ANSI só é emitido quando `stderr` é TTY e `NO_COLOR` não está
   setado (mesma condição da barra de progresso, ADR-15).
4. **Duas caras, um conteúdo.** Humano no `stdout` (pt-BR) e máquina em `--json`
   (chaves em inglês). Os **números são idênticos** nos dois modos: vêm de
   `PlanSummary`/`RunOutcome`, nunca formatados a partir de string (ADR-13/ADR-14).
5. **Toda mensagem de erro tem "o que fazer".** Um bloco de erro sem a próxima
   ação (reconectar, habilitar long paths, `--exclude`, `--rebuild`) é bug de UX.
6. **Silêncio é um modo legítimo.** `--quiet`: nada no `stdout`, nada no
   `stderr`, só o exit code. É o modo do Agendador de Tarefas.
7. **Largura e unicode são assumidos**: tabelas em ASCII (sem box-drawing) e
   quebra em 100 colunas quando `COLUMNS` existe e é menor; a barra de progresso
   nunca quebra linha.

## Tom das mensagens (pt-BR, direto, sem entusiasmo)

| Situação | Texto |
|---|---|
| Sucesso | `copiados 1241 (12,4 GiB) em 06:12 · erros 0` |
| Nada a fazer | `nada a fazer: 0 novos, 0 alterados, 1241 inalterados (3,1 s)` |
| Dry-run | `PLANO` (maiúsculo, seguido de tabela) — nunca "simulação", nunca "vamos copiar!" |
| Aviso | `aviso: origem e destino no mesmo volume: não protege contra falha do disco` |
| Erro de item | `erro: D:\Fotos\relatório:2026.pdf → caracteres inválidos em exFAT (':' não é permitido)` |
| Erro fatal | `destino indisponível em E:\backup; reconecte e rode novamente para retomar` |
| Interrupção | `interrompido: 300 copiados e registrados; rode o mesmo comando para retomar` |

Nunca: emoji decorativo, "sucesso!", "Ops!", pontos de exclamação, texto em
inglês na saída humana (exceto códigos `E_*` e caminhos).

## Wireframes

### Tela/comando: `bhd --help`

```
bhd — backup incremental de pastas para HD externo

USO
  bhd <comando> [opções]

COMANDOS
  init     cria ou atualiza um perfil de backup em bhd.toml
  doctor   verifica o destino antes de copiar (pré-voo, não escreve nada)
  status   mostra o que mudou desde o último backup (não copia nada)
  run      planeja e copia as diferenças para o destino

OPÇÕES GLOBAIS
  --profile <nome>   perfil de bhd.toml            --json     saída de máquina no stdout
  --help             mostra esta ajuda             --quiet    só o código de saída
  --version          versão do bhd e do schema     --verbose  detalhe de diff/hash por item

CÓDIGOS DE SAÍDA
  0 ok · 3 concluído com erros parciais · 10 uso · 11 configuração · 20 pré-voo
  21 já em execução · 30 destino indisponível · 31 sem espaço · 40 falha de verificação
  50 manifesto incompatível · 60 interrompido · 70 erro interno

EXEMPLOS
  bhd init --name fotos --source "D:\Fotos" --dest "E:\backup"
  bhd doctor --profile fotos
  bhd run --profile fotos --dry-run
  bhd run --profile fotos --delete --verify
```

### Tela/comando: `bhd doctor --dest "E:\backup"`

```
PRÉ-VOO  destino: E:\backup

  ✔ destino existe e é gravável
  ✔ espaço livre suficiente (1,8 TiB livres; 12,4 GiB a enviar, reserva 100 MiB)
  ✔ sistema de arquivos: exFAT (limite de 4 GiB por arquivo)
  ✔ destino não está dentro da origem
  ✔ manifesto: encontrado, schema 1, íntegro (última execução 2026-10-15 22:14, limpa)
  ! colisão de nome no destino: "Docs\Relatório.pdf" e "Docs\relatório.pdf"

  1 aviso · exit 0

  o que fazer: rode `bhd run --dry-run` e ajuste um dos nomes (ou use --exclude "Docs\relatório.pdf")
```

### Tela/comando: `bhd run --dry-run`

```
PLANO  perfil 'fotos' → E:\backup

  novos        1204 arquivos    12,1 GiB
  alterados      37 arquivos   310 MiB
  inalterados  8 502 arquivos   – (não serão reescritos)
  obsoletos      12 arquivos   210 MiB   (--delete desligado: nada será removido)
  pulados         3 arquivos    –        (2 symlinks, 1 filtro)

  destino: 1,8 TiB livres · verificação: desligada · paralelismo: 1

  nada foi copiado nem removido (--dry-run). Para executar: remova --dry-run.
```

### Tela/comando: `bhd run` (execução com progresso)

```
COPIANDO  perfil 'fotos' → E:\backup    [jobs 1]  (Ctrl+C interrompe e permite retomar)

  [############------------]  812/1241   8,1 GiB / 12,4 GiB   ETA 00:02:10
  copiando  Fotos\2024\12\IMG_4471.CR3  (24,6 MB)

  ──────────────────────────────────────────────────────────────────────────
  copiados 1241 (12,4 GiB) em 06:12 · erros 2 · exit 3
  erros:
    erro: Fotos\relatório:2026.pdf → caracteres inválidos em exFAT (':' não é permitido)
    aviso: Docs\planilha.xlsx → arquivo em uso; será tentado no próximo backup
  log: E:\backup\.bhd\logs\bhd-20261016-221403.log
```

Sem TTY (tarefa agendada), a mesma execução emite **uma linha por item** apenas
em `--verbose` e, fora isso, só as duas últimas linhas do bloco acima no `stderr`.

### Tela/comando: `bhd status`

```
STATUS  perfil 'fotos'

  origem   D:\Fotos            destino  E:\backup (exFAT, 1,8 TiB livres)
  último backup   2026-10-15 22:14 (há 21 h) · 1241 arquivos · 12,4 GiB
  manifesto       schema 1 · íntegro · última execução limpa

  a enviar   37 arquivos, 310 MiB           a remover  12 arquivos, 210 MiB (com --delete)
  inalterados 8 502                         já no destino  1241

  nada foi copiado (status). Para copiar: bhd run --profile fotos
```

### Tela/comando: `bhd init`

```
PERFIL CRIADO  'fotos'

  arquivo   C:\Users\HIGO\.config\backuphd\bhd.toml
  origem    D:\Fotos            destino  E:\backup

  nada foi escrito no destino.

  próximo passo:
    bhd doctor --profile fotos      # confere o destino antes do primeiro backup
```

### Blocos de erro fatal (modelo único)

```
ERRO  destino indisponível em E:\backup (drive removido?)

  interrompido: 300 copiados e registrados no manifesto
  exit 30

  o que fazer:
    1. reconecte o HD externo no mesmo caminho (E:\backup)
    2. rode novamente: bhd run --profile fotos
       (os 300 arquivos já copiados não serão recopiados)
```

### Blocos de erro de pré-voo (duas variações que definem o tom)

```
ERRO  o destino E:\backup está DENTRO da origem D:\Fotos
      copiar aqui faria o backup incluir a si mesmo, indefinidamente.
  exit 20 · o que fazer: escolha um destino fora de D:\Fotos (ex.: F:\backup) ou use --exclude "E:\backup"
```

```
ERRO  já existe uma execução em andamento neste destino
      pid 8124 (DESKTOP, iniciada 14:02) · lock: E:\backup\.bhd\lock
  exit 21 · o que fazer: espere terminar, ou verifique com `bhd status`;
      se o processo morreu, rode de novo (lock órfão é assumido com aviso)
```

## Fluxos de Usuário (User Flows)

### Fluxo: primeiro backup (onboarding)

1. `bhd init --name fotos --source "D:\Fotos" --dest "E:\backup"` → grava
   `bhd.toml`, **não escreve no destino**, imprime o próximo passo (ADR-02).
2. `bhd doctor --profile fotos` → 6 checagens; cada falha leva a um bloco de erro
   com "o que fazer"; avisos (mesmo volume, limite exFAT, colisão de caixa) não
   impedem o passo 3.
3. `bhd run --profile fotos --dry-run` → tabela PLANO com os números reais; o
   usuário confere tempo/espaço antes de gastar 20 minutos de USB.
4. `bhd run --profile fotos` → barra de progresso, resumo, log no destino.
5. Usuário desconecta o HD depois de ler `exit 0` e a linha do log.

### Fluxo: backup rotineiro (agendado)

1. Usuário pluga o HD; o Agendador de Tarefas chama
   `bhd run --profile fotos --json >> C:\logs\bhd.jsonl` sem TTY, sem stdin.
2. Sem TTY: sem barra, sem cor, sem pergunta; `stdout` recebe **um** objeto JSON.
3. Exit code decide o alerta: 0 → nada; 3 → aviso agregado; 20/30 → "HD não
   plugado"; 21 → "execução anterior ainda rodando"; 50/70 → investigar.
4. Numa execução normal, a segunda chamada do dia responde em segundos com
   `nada a fazer`.

### Fluxo: interrupção e retomada

1. `bhd run --profile fotos` → Ctrl+C no item 300.
2. `main()` captura `KeyboardInterrupt`: conclui o item em voo, commita o que
   terminou, grava `clean_shutdown=0`, libera o lock, imprime o bloco de
   interrupção, exit 60.
3. Usuário roda o **mesmo comando**: pré-voo detecta `clean_shutdown=0`, remove
   `.bhd-tmp-*` órfãos (com aviso), re-stat e reuso do manifesto; imprime
   `retomando de execução anterior: 0 novos, 941 pendentes` e continua.
4. Ao final: `clean_shutdown=1` e um único resumo agregado (nunca dois resumos).

### Fluxo: espelho com remoção (usuário avançado)

1. `bhd run --profile fotos --delete --dry-run` → seção `obsoletos` **detalhada**
   (lista de caminhos, até 20, seguida de "e mais N arquivos"), nada removido.
2. `bhd run --profile fotos --delete` → remoções listadas ao final, registradas
   em `deletions`; resumo separa "removidos" de "erros".
3. Primeira execução de um perfil sem manifesto: **0 removidos** e aviso
   (CB-17), nunca um espelho destrutivo baseado em ausência de referência.

### Fluxo: diagnóstico de destino estranho

1. `bhd run` falha com exit 20 → bloco de erro com o motivo específico.
2. Usuário roda `bhd doctor --dest "E:\backup"` → as 6 checagens isolam qual
   delas falhou (montagem, permissão, espaço, FS, destino dentro da origem,
   manifesto).
3. Se o manifesto estiver corrompido, `doctor` explica o modo reparação
   (`manifesto reconstruído: N arquivos adotados`) e avisa que nada será
   removido nessa passagem.

## Componentes e Widgets

Componentes são funções/objetos de apresentação em `cli/reporting/` — sem
dependência de biblioteca de UI.

| Componente | Props/Estado | Comportamento |
|---|---|---|
| `HumanReporter` | `stream` (stdout/stderr), `color: bool`, `verbosity: 0\|1\|2` | Formatador principal em pt-BR. `color` só é `True` quando TTY e sem `NO_COLOR`; quando `--json` está ativo, escreve **só** no `stderr`. |
| `PlanTable` | `summary: PlanSummary`, `dest: str`, `delete_enabled: bool`, `verify: bool`, `jobs: int` | Renderiza a tabela PLANO (contagens, bytes, avisos entre parênteses, rodapé "nada foi copiado"). Formata bytes com `_format_bytes` (GiB/MiB, 1 decimal, vírgula decimal). |
| `ProgressBar` | `total: int`, `done: int`, `bytes_done: int`, `bytes_total: int`, `started_ms: int`, `enabled: bool` | Barra de 24 colunas + contador + ETA. Atualiza no máximo 10×/s (throttle); ao terminar, limpa a linha (`\r` + espaços) para não poluir o resumo. `enabled=False` faz todos os métodos virarem no-op. |
| `SummaryBlock` | `outcome: RunOutcome`, `run_id: int`, `log_path: str` | Bloco final: contagens em uma linha, lista de erros (máx. 10 + "e mais N"), caminho do log. É o mesmo conteúdo que alimenta `counts`/`errors` do JSON. |
| `ErrorBlock` | `code: str`, `title: str`, `details: Sequence[str]`, `exit_code: int`, `actions: Sequence[str]` | Modelo único de erro fatal: título, detalhes, `exit N` e lista numerada de "o que fazer". Nenhum erro sai por outro formato. |
| `WarningLine` | `code: str`, `message: str` | `aviso: <mensagem>` em uma linha, sem `exit` e sem interromper; agrega contagem no fim do bloco. |
| `JsonReporter` | `outcome`, `plan \| None`, `run_id`, `stream=stdout` | Serializa **um único** objeto JSON (`json.dumps(..., ensure_ascii=False)`), com chaves: `status`, `exit_code`, `counts{new,changed,unchanged,skipped,deleted,errors}`, `bytes{copied,to_copy,to_delete}`, `errors[{code,path,severity,message}]`, `plan[{action,path,size}]` (só em `--dry-run`/`status`), `run_id`, `started_at`, `duration_ms`, `dest`. |
| `StatusTable` | `profile`, `source`, `dest_info`, `last_run`, `pending_summary` | Bloco STATUS: origem/destino, idade do último backup, o que falta enviar/remover, rodapé "nada foi copiado". |
| `DoctorChecks` | `checks: Sequence[PreflightCheck]` | Lista de 6 linhas com `✔`/`!`/`✖` + contagem de avisos + `exit N` + linha de ação agregada. |
| `InitPanel` | `profile`, `config_path`, `source`, `dest` | Confirmação do `init` com a garantia explícita "nada foi escrito no destino" e o próximo passo recomendado. |
| `ExitCodeTable` | — | Constante única (fonte de verdade dos textos do `--help` e do README); `errors.ExitCode` fornece os valores — proibido duplicar números em string. |

### Tabela de códigos de saída (contrato de UX)

| Código | Classe | Texto no `--help` | Comportamento do chamador esperado |
|---|---|---|---|
| 0 | sucesso | `ok` | nada a fazer |
| 3 | parcial | `concluído com erros parciais` | ler `errors[]`; o backup pode ser reexecutado |
| 10 | uso | `uso` | corrigir argumentos |
| 11 | configuração | `configuração` | corrigir `bhd.toml`/perfil |
| 20 | pré-voo | `pré-voo` | plugar destino, corrigir caminho, `--exclude`, `--rebuild` |
| 21 | concorrência | `já em execução` | esperar ou investigar lock |
| 30 | destino sumiu | `destino indisponível` | reconectar e reexecutar (retoma) |
| 31 | espaço | `sem espaço` | liberar espaço |
| 40 | verificação | `falha de verificação` | investigar mídia; reexecutar com `--verify` |
| 50 | manifesto | `manifesto incompatível` | atualizar `bhd` ou usar outro destino |
| 60 | interrompido | `interrompido` | reexecutar para retomar |
| 70 | interno | `erro interno` | abrir issue com o log |

## Etapas de Implementação Visual

### Etapa 1 — Ajuda, uso e contrato de código de saída

**O que o usuário vê:** `bhd --help` com comandos, opções globais, tabela de
exit codes e exemplos; `bhd run --help` idem por comando; argumento inválido
imprime o bloco de uso e sai com 10 (não 2).
**Critério de aceite:**
- `bhd --help` contém os 4 comandos, as chaves globais, os 12 códigos com texto e ≥ 4 exemplos.
- `bhd run --help` contém os exemplos de `--dry-run`, `--delete`, `--verify`, `--json`.
- `bhd frobnicate` → mensagem de uso no `stderr`, nada no `stdout`, exit 10.
**Arquivos:** `cli/parser.py`, `cli/main.py`, `cli/reporting/human.py` (`ExitCodeTable`), `core/errors.py`.

### Etapa 2 — Pré-voo e plano (`doctor`, `status`, `run --dry-run`)

**O que o usuário vê:** `DoctorChecks` com as 6 checagens, avisos e linha de
ação; `PlanTable` do dry-run com contagens, bytes e rodapé "nada foi copiado";
`StatusTable`; `InitPanel`; blocos de erro de pré-voo (destino dentro da origem,
sem espaço, colisão de nome).
**Critério de aceite:**
- `bhd run --dry-run` imprime PLANO com as 5 categorias e o rodapé; nenhuma escrita no destino (verificado por hash da árvore no teste).
- Cada `PreflightError` tem bloco de erro com `exit 20` e ≥ 1 ação concreta.
- `bhd doctor` em destino saudável → 6 × `✔`, `0 avisos · exit 0`.
- `bhd init` termina com a linha "nada foi escrito no destino." e o próximo passo.
**Arquivos:** `cli/reporting/human.py`, `cli/commands/{doctor_cmd.py,status_cmd.py,init_cmd.py,run_cmd.py}`, `cli/reporting/progress.py` (esqueleto desligado).

### Etapa 3 — Execução: progresso, resumo e erros por item

**O que o usuário vê:** `ProgressBar` durante a cópia; `SummaryBlock` ao final
(contagens, erros em lista, caminho do log); `WarningLine` para avisos;
`ErrorBlock` de interrupção (exit 60) e de destino sumiu (exit 30) com instrução
de retomada.
**Critério de aceite:**
- Com `stderr` TTY: barra atualiza ≥ 1×/s e some antes do resumo; com `stderr` redirecionado: **nenhuma** barra, nenhum caractere ANSI.
- Resumo com erro de item ⇒ `exit 3` e a lista de erros cita caminho + motivo; com 0 erros ⇒ `exit 0`.
- Ctrl+C no meio: bloco de interrupção com contagem de copiados, `exit 60` e a linha "rode o mesmo comando para retomar".
- `--verbose`: uma linha por item (`copiando`/`copiado`/`pulado` + bytes + ms); sem `--verbose`: nenhuma linha por item.
**Arquivos:** `cli/reporting/{progress.py,human.py}`, `cli/commands/run_cmd.py`, `core/executor.py` (eventos do `Reporter`).

### Etapa 4 — Contrato `--json` e modo silencioso

**O que o usuário vê:** `bhd run --dry-run --json | python -m json.tool` válido;
`bhd status --json`; `bhd run --json` com log humano em `stderr`; `bhd run
--quiet` sem nenhuma saída.
**Critério de aceite:**
- Saída `--json` é **um** objeto JSON (`json.loads` do `stdout` inteiro funciona) em sucesso, aviso e erro.
- Chaves obrigatórias presentes em todos os casos; `errors[].code` sempre `E_*`; nenhum texto humano no `stdout`.
- Números idênticos entre `--json` e a saída humana para o mesmo destino (teste comparando os dois modos sobre o mesmo fixture).
- `--quiet`: `stdout` e `stderr` vazios, exit code correto (3 em execução com erro de item).
**Arquivos:** `cli/reporting/json_out.py`, `cli/reporting/human.py`, `cli/commands/{run_cmd.py,status_cmd.py}`.

### Etapa 5 — Polimento, log e agendamento

**O que o usuário vê:** linha "log: <caminho>" no resumo, arquivo de log com uma
linha por item e rotação de 20; aviso de `NO_COLOR`/largura respeitado;
`bhd --version` (`bhd 1.0.0 (manifest schema 1, python 3.11.9)`); bloco de erro
de manifesto incompatível (exit 50) e de reparação (`manifesto reconstruído: N
arquivos adotados`).
**Critério de aceite:**
- Execução sem TTY redirecionada para arquivo de log: nenhuma barra, nenhum `\r`, arquivo legível linha a linha.
- Bloco de resumo cita o caminho do log existente e o arquivo contém as linhas dos itens.
- `NO_COLOR=1` com TTY: nenhuma sequência ANSI na saída.
- Bloco de erro do exit 50 cita as duas versões de schema; o de reparação cita a contagem de adotados e a garantia "nada foi removido neste modo".
**Arquivos:** `cli/reporting/{human.py,progress.py}`, `cli/main.py`, `cli/commands/doctor_cmd.py`, `README.md` (mesma tabela de exit codes).
