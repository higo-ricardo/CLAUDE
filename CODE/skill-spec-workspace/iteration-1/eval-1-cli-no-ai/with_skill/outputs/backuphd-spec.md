# SPEC — BackupHD (CLI Python para backup incremental em HD externo)

`bhd` é uma ferramenta de linha de comando em Python que copia pastas escolhidas
para um HD externo mantendo o destino sincronizado de forma **incremental**:
só os arquivos novos ou alterados desde a última execução são copiados, e um
**manifesto** persistido dentro do próprio HD externo é a fonte de verdade do
que já está lá. Ele é feito para rodar duas vezes: na primeira, copia tudo; nas
seguintes, responde em segundos se nada mudou.

A peça central da arquitetura é a separação entre **planejar** (varrer a origem,
comparar com o manifesto e produzir um plano de ações — sem tocar no destino) e
**executar** (aplicar o plano com escrita atômica, commit incremental no
manifesto e retomada após interrupção). Todo o núcleo roda só com a biblioteca
padrão do Python, sem rede e sem IA: nada é enviado para fora da máquina e o
manifesto vive no destino, não numa nuvem nem na máquina de origem. O binário
não existe nesta versão: entrega-se um pacote instalável (`pip install`/`uv tool`),
com a decisão registrada em ADR.

---

## Premissas assumidas (entrevista não-interativa)

Esta spec foi gerada por um agente sem usuário para responder. As respostas
abaixo substituem a entrevista em duas interações do fluxo da skill e ficam
explícitas para revisão — **tudo o que vier daqui é "inferido" e editável**.

| # | Pergunta da entrevista | Resposta assumida |
|---|---|---|
| A1 | Nome e objetivo | Ferramenta CLI chamada **BackupHD** (comando `bhd`): backup incremental de pastas para HD externo. |
| A2 | Tecnologias já decididas | **Python 3.11+**, sem framework de IA. Núcleo **somente stdlib** (ADR-04). Empacotamento com `pyproject.toml` + `uv`. |
| A3 | Tipo de projeto | **CLI** (não é PWA, não tem servidor, não tem GUI). |
| A4 | IA/LLM | **Nenhuma** — nenhum arquivo condicional (`agentic-systems.md` / `python-ai-api.md`) foi consultado. |
| A5 | Interface visual | Sem GUI. Há interface **de terminal** (texto), tratada na seção 6 e no plano `<slug>-design-ux.md` como experiência de linha de comando: ajuda, progresso, tabelas de plano, resumo. Referência visual: nenhuma — a skill propõe do zero (tom/mini-contrato de saída na seção 6). |
| A6 | Origem/destino concretos | Origem: uma ou mais pastas locais configuradas por perfil. Destino: HD externo montado como caminho (`E:\backup` no Windows, `/mnt/hd/backup` no Linux/macOS). |
| A7 | Sistema operacional alvo | **Windows primeiro** (NTFS no disco local, exFAT/NTFS no HD), código portátil para Linux/macOS via `pathlib`, com os pontos específicos de SO isolados em `infra/` (ADR de portabilidade, seção 4). |
| A8 | Requisitos em aberto | Não perguntados: preenchidos a partir de `references/rf-nfr-baseline.md` (seção CLI), marcados como origem "Inferido (baseline CLI)". |
| A9 | Perfis/persistência de config | Assumido `bhd.toml` no diretório do usuário, com perfis nomeados (`[profiles.fotos]`) e flags que sobrescrevem o perfil. |
| A10 | Frequência de uso | Execução manual às vezes, agendada (Agendador de Tarefas/cron) a maioria — logo, **modo não-interativo é o caminho principal**, não um extra. |

---

## Sumário

- [Título + parágrafo de abertura](#título--parágrafo-de-abertura)
- [Premissas assumidas (entrevista não-interativa)](#premissas-assumidas-entrevista-não-interativa)
- [1. Visão](#1-visão)
- [2. ADRs (Decisões de Arquitetura por Etapa)](#2-adrs-decisões-de-arquitetura-por-etapa)
  - [2.1 Onboarding](#21-onboarding) · [2.2 Setup Inicial](#22-setup-inicial) · [2.3 Componentes](#23-componentes) · [2.4 Frontend](#24-frontend) · [2.5 Backend](#25-backend) · [2.6 API](#26-api-se-necessário) · [2.7 Configurações de PWA](#27-configurações-de-pwa) · [2.8 Testes](#28-testes)
- [3. Requisitos Funcionais](#3-requisitos-funcionais)
- [4. Requisitos Não Funcionais](#4-requisitos-não-funcionais)
- [5. Regras de Negócio e Casos de Borda](#5-regras-de-negócio-e-casos-de-borda)
- [6. Design e UX](#6-design-e-ux) — estrutura do plano [`backuphd-design-ux.md`](backuphd-design-ux.md)
- [7. Arquitetura](#7-arquitetura)
- [8. Modelagem de Código](#8-modelagem-de-código) — estrutura do plano [`backuphd-code-model.md`](backuphd-code-model.md)
- [9. Modelagem de Dados](#9-modelagem-de-dados) — estrutura do plano [`backuphd-data-model.md`](backuphd-data-model.md)
- [10. Estratégia de Entregas por Fases (Milestones)](#10-estratégia-de-entregas-por-fases-milestones)
- [Planos separados da entrega](#planos-separados-da-entrega)

Convenção de origem usada nas seções 3, 4 e 5: **Pedido** = veio do pedido do
usuário ("CLI Python, backup incremental de pastas para HD externo, sem IA") ou
de uma premissa A1–A10; **Inferido** = baseline de mercado para CLIs
(`references/rf-nfr-baseline.md`) ou padrão do domínio de backup.

---

## 1. Visão

## Problema

Copiar uma pasta grande para um HD externo à mão (arrastar no explorador) obriga
o usuário a decidir o que sobrescrever, reescreve arquivos que não mudaram — o
que em USB 3.0 leva horas por causa de 20 GB de fotos que continuam idênticas —
e não deixa nenhum registro confiável do que foi copiado. Ferramentas de
sincronização genéricas existentes fazem mais do que se precisa (nuvem, daemons,
contas) ou fazem menos do que é seguro (sobrescrevem sem verificar, deletam por
padrão, morrem no meio da cópia e deixam o destino num estado que ninguém
consegue auditar). O que falta é uma ferramenta pequena, local, sem rede, que
diga **exatamente o que vai fazer antes de fazer**, copie só o que mudou e nunca
deixe o destino pior do que estava.

## Escopo

**Entra nesta versão (v1):**

- Comandos `bhd run`, `bhd status`, `bhd doctor` e `bhd init`.
- Uma ou mais origens por perfil (config `bhd.toml`), um destino por perfil.
- Detecção incremental de novos/alterados/obsoletos por tamanho + mtime (caminho
  rápido) e hash BLAKE2b (confirmação).
- Cópia com escrita atômica (arquivo temporário + rename), verificação opcional
  pós-cópia, retomada após interrupção e lock de destino.
- Manifesto em SQLite dentro do destino (`<destino>/.bhd/manifest.db`), com
  histórico de execuções e log de arquivos removidos.
- `--dry-run` (planeja sem escrever), `--delete` (espelha remoções, opt-in),
  `--verify`, `--json`, `--jobs`, `--exclude`/`--include`.
- Códigos de saída distintos por classe de erro; `--help` com exemplos.
- Pré-voo (`bhd doctor`): destino montado, espaço livre, tipo de sistema de
  arquivos, permissão de escrita, destino dentro/igual à origem.

**Fica explicitamente fora (v1):**

- Restaurar arquivos (`bhd restore`): o destino é uma cópia legível em formato
  normal, restaurar é copiar de volta com o explorador/`xcopy`.
- Retenção de versões antigas de arquivos alterados (histórico/snapshots) — o
  modo padrão é espelho; ver ADR-20.
- Criptografia em repouso, deduplicação de blobs, compressão, backup para nuvem
  ou qualquer operação de rede.
- Daemon/agendador embutido (o agendamento é do SO: Agendador de Tarefas/cron).
- Backup de estado do sistema, bancos abertos, imagens de disco, VSS/shadow copy.
- Interface gráfica e sincronização bidirecional.
- IA/LLM de qualquer tipo: nada de resumo inteligente de conflitos, classificação
  de arquivos ou embeddings.

## Usuários

- **Dono do backup (usuário primário)**: uma pessoa que tem uma ou duas pastas
  grandes (fotos, documentos, projetos) e um HD externo. Roda `bhd doctor` quando
  pluga o HD, `bhd status` para ver o que mudou e `bhd run` para copiar. Precisa
  ver **antes** da cópia o que vai ser copiado e deletado, e depois uma linha de
  resumo com contagens, bytes e erros.
- **Operador de agendamento (mesma pessoa, outro chapéu)**: cria uma tarefa do
  Windows/cron chamando `bhd run --profile fotos --json >> log`. Precisa que a
  execução nunca peça input, que o código de saída diga o que aconteceu e que
  rodar duas vezes não estrague nada.
- **Futuro mantenedor (você mesmo daqui a 6 meses)**: lê a spec, o
  `backuphd-code-model.md` e o `backuphd-data-model.md` para adicionar retenção
  de versões ou um novo probe de destino sem reler o código inteiro.

---

## 2. ADRs (Decisões de Arquitetura por Etapa)

Formato: só entra aqui decisão com **mais de uma opção razoável**. O restante
das seções apenas implementa o que está decidido aqui; em caso de conflito, o ADR
vence.

### 2.1 Onboarding

Primeira experiência: não há cadastro, login, tour nem conta — é uma ferramenta
local. O "onboarding" é levar o usuário de zero até o primeiro plano correto em
dois comandos.

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-01** | Sem cadastro/login/telemetria; o onboarding é `bhd init --source <pasta> --dest <caminho>` gravando um perfil em `bhd.toml` | Ferramenta local de usuário único: autenticação só adicionaria estado e superfície de erro; o "usuário" é o dono do SO |
| **ADR-02** | `bhd init` **não escreve no destino**; termina imprimindo o comando de pré-voo `bhd doctor --profile <nome>` como próximo passo | Primeira execução é onde um erro de destino (HD errado, letra de unidade trocada depois de reiniciar) causa o pior dano; validar antes de ter qualquer escrita torna o primeiro passo reversível |
| **ADR-03** | Estado vazio é mensagem explícita, não silêncio: destino sem `.bhd/manifest.db` → "primeiro backup deste destino: N arquivos serão copiados (X GiB). Confirme com `--dry-run`." | Um destino já populado e sem manifesto é o caso perigoso (origem trocada, HD errado); inferir "copia tudo" silenciosamente esconde isso |

### 2.2 Setup Inicial

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-04** | **Zero dependências de runtime** (só stdlib); dev-deps (`pytest`, `ruff`, `mypy`) isoladas em extras | A ferramenta roda em máquina sem rede e às vezes via tarefa agendada com PATH mínimo; `pip install <lib>` num upgrade futuro não deve poder quebrar um backup, e a superfície de supply chain fica nula |
| **ADR-05** | Python **3.11+** com `pyproject.toml` (PEP 621), ambiente e lock por **`uv`**; layout `src/` | 3.11 dá `tomllib` (config sem dependência), `ExceptionGroup`/`except*` e melhorias de typing que o núcleo usa; layout `src/` evita import acidental do pacote não-instalado nos testes |
| **ADR-06** | Lint/format **`ruff`** e tipos **`mypy --strict`** no núcleo (`core/`), configurados no `pyproject.toml` | Ferramenta que decide sobrescrever arquivo não pode depender de revisão visual; `mypy --strict` em `core/` é onde estão as regras, não vale impor em `infra/` onde há `os`/`ctypes` |
| **ADR-07** | CI em GitHub Actions com matriz **windows-latest / ubuntu-latest**, etapa de lint+tipos+testes | Windows é alvo primário mas o núcleo é portátil; rodar em Linux pega separador de caminho e case-sensitivity embutidos por acidente no código |

### 2.3 Componentes

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-08** | Núcleo puro (`core/`: varredura, filtros, diff, plano, políticas) separado de adaptadores (`infra/`: SQLite, hashing, I/O atômico, lock, probe de SO) e da casca (`cli/`) | É o que permite testar decisão de "copiar/deletar/pular" sem tocar em disco e sem fingir SQLite; e permite trocar manifesto por outra forma (arquivo JSON, futuro índice em memória) sem mexer nas regras |
| **ADR-09** | Fluxo em **duas fases explícitas**: `plan` (não escreve no destino) e `execute` (aplica plano + commita manifesto) | O usuário precisa revisar o que vai acontecer, e o `--dry-run` deixa de ser um caminho de código paralelo (que divergiria do caminho real): é a mesma fase 1, só sem fase 2 |
| **ADR-10** | O **manifesto mora no destino** (`<destino>/.bhd/`), nunca na origem | O par (origem, destino, manifesto) tem de ser coerente: se o manifesto estivesse na origem, apontar para outro HD copiaria tudo ou, pior, deletaria tudo com `--delete` |
| **ADR-11** | Um **perfil = um destino** (e N origens dentro dele); um mesmo disco pode ter vários destinos em pastas diferentes | Deletar por ausência de arquivo só é seguro dentro de um namespace conhecido; misturar dois discos com o mesmo manifesto é a receita para o `--delete` apagar a origem errada |

### 2.4 Frontend

Interface do produto é o terminal.

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-12** | CLI com **`argparse` da stdlib** (subcomandos `init`/`doctor`/`status`/`run`), sem Click/Typer | `argparse` atende subcomandos, `--help` e mensagens de erro sem trazer dependência (ADR-04); Click/Typer ganham em ergonomia grande, que não é o caso de 4 comandos |
| **ADR-13** | Saída **humana por padrão**, `--json` para máquina, `--quiet` para só exit code; formatos com campos estáveis documentados, nunca texto de log como contrato | A mesma ferramenta é usada por humano no terminal e por tarefa agendada que faz parsing; separar os dois modos evita que uma melhoria de mensagem quebre o script |
| **ADR-14** | Mensagens em **pt-BR**, mas **códigos de erro estáveis em inglês** (`E_DEST_UNREACHABLE`) e presentes no `--json` | Usuário único brasileiro → idioma humano; script não deve depender de texto traduzido → chave estável em inglês |
| **ADR-15** | Progresso **só quando `stderr` é TTY e não há `--json`/`--quiet`**; uso de barra de progresso simples com bytes/arquivo/ETA | Progresso em log agendado polui o arquivo e quebra parsing; e a barra é a diferença entre "parece travado" e "está copiando 12 GiB" |
| **ADR-16** | Nunca pedir input interativo durante execução; toda decisão tem flag (`--yes` para confirmar operação destrutiva em TTY, e sem flag destrutiva o padrão é nunca deletar) | Compatível com Agendador de Tarefas, onde stdin não existe |

### 2.5 Backend

Núcleo de execução (não há servidor; "backend" = motor de cópia + estado).

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-17** | Manifesto em **SQLite via `sqlite3` stdlib**, arquivo único, `journal_mode=TRUNCATE` | Necessário consultar/atualizar item a item com commit incremental e retomada; JSON reescrito a cada arquivo seria lento e um corte de energia no meio da reescrita perde o arquivo inteiro. `TRUNCATE` (não `WAL`) evita arquivos `-wal`/`-shm` que sobrevivem no HD removível e confundem backup manual posterior |
| **ADR-18** | Detecção de mudança em **duas camadas**: caminho rápido por `(tamanho, mtime_ns, modo)` e confirmação por **BLAKE2b** (`hashlib.blake2b`, 128 bits) quando o rápido é inconclusivo ou quando `--rehash`/`--verify` | Hash de 20 GB a cada execução transforma backup de 30 s em backup de 20 min; BLAKE2b já vem na stdlib e é mais rápido que SHA-256 em arquivo grande, sem exigir dependência (`xxhash` seria mais rápido, mas custa ADR-04) |
| **ADR-19** | Escrita atômica: copiar para `<nome>.bhd-tmp-<pid>` no destino, `flush`+`fsync`, `os.replace`; manifesto commita **uma transação por arquivo copiado** | `os.replace` é atômico no mesmo sistema de arquivos, então não existe destino com arquivo truncado; commit por arquivo é o que dá retomada real depois de Ctrl+C/cabo puxado |
| **ADR-20** | Modo padrão é **espelho incremental sem histórico**: arquivo alterado é sobrescrito no destino; retenção de versões antigas fica fora da v1 | Manter versões exige política de espaço e coleta; o uso real aqui é "o HD é a cópia", não "o HD é o arquivo-morto". O ponto de extensão (`RetentionPolicy`) existe na seção 8 para não exigir refatoração depois |
| **ADR-21** | **Não deletar por padrão**; `--delete` remove do destino o que sumiu da origem, sempre registrado em `deletions` e sempre exigindo `--dry-run` prévio na primeira execução de um perfil | O modo destrutivo é o único que pode causar perda irreversível; torná-lo opt-in preserva o pior caso como "destino com lixo a mais" em vez de "arquivo perdido" |
| **ADR-22** | Lock de destino em `<destino>/.bhd/lock` com PID+host+timestamp; lock órfão (PID inexistente) é roubado **com aviso**; lock vivo → exit 21 | Duas tarefas agendadas sobrepostas escrevendo no mesmo manifesto corrompem o índice; abortar é mais barato que reparar |
| **ADR-23** | Paralelismo por `--jobs N` com `ThreadPoolExecutor`, **default 1** | Cópia para HD externo é limitada pelo disco (seek), não pela CPU; paralelizar num HDD pode piorar. `--jobs 4` em SSD/NVMe fica disponível para quem sabe o que está fazendo |
| **ADR-24** | **Sem dependência externa de verificação**: `--verify` relê o arquivo copiado e compara BLAKE2b com a origem; default desligado | Releitura dobra I/O; como o manifesto é commitado só depois do `os.replace` + fsync, o risco residual é mídia ruim, que é exatamente o caso em que `--verify` se paga |
| **ADR-25** | Política de **symlink: não seguir, não copiar; registrar como `SKIPPED_SYMLINK`** por padrão (`--follow-symlinks` para mudar) | Seguir symlink em Windows exige privilégio e pode produzir loop infinito ou cópia de algo fora da pasta escolhida; pular com relatório é previsível |
| **ADR-26** | Erro de I/O transitório (drive desconectado, `WinError 32` arquivo em uso) → **retry com backoff** (3 tentativas, 2 s/8 s/30 s) e, esgotado, **aborta a execução com manifesto consistente** (exit 30) em vez de continuar item a item | Se o HD caiu, o resto da fila é ruído; parar agora preserva retomada e evita uma enxurrada de erros iguais no relatório |
| **ADR-27** | Pré-voo bloqueia: destino não montado/inexistente, destino igual ou subpasta da origem, `--delete` sem manifesto, espaço livre < (pendente + 1%), arquivo da origem maior que limite do FS de destino | Falhar cedo, com mensagem única e exit code próprio, custa segundos; falhar no meio custa horas de cópia parcial |

### 2.6 API *(se necessário)*

**Não se aplica, porque** o BackupHD é um processo local sem servidor, sem
endpoint e sem cliente de rede — nenhum contrato REST/GraphQL/RPC existe. A
interface máquina-legível da ferramenta (contrato do `--json` e os códigos de
saída) faz o papel de API de fato e está especificada na seção 4 (NFR de saída
máquina-legível) e na seção 6/`backuphd-design-ux.md`, não aqui.

### 2.7 Configurações de PWA

**Não se aplica, porque** não é PWA: não há manifest web, service worker, cache
offline nem instalabilidade em navegador. A "instalação" aqui é de pacote Python
(ADR-28) e está registrada em 2.2/2.8.

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-28** | Distribuição v1 como pacote instalável (`uv tool install .` ou `pipx install .`), sem PyInstaller; entry point `bhd = backuphd.cli.main:main` | Congelar binário com PyInstaller atrapalha o uso do `sqlite3`/`hashlib`, adiciona passo de build e não é necessário: o usuário-alvo tem Python. O zipapp/PyInstaller fica como ADR futuro se aparecer máquina sem Python |

### 2.8 Testes

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-29** | `pytest`, com **filesystem real em `tmp_path`** para integração (não mock de `os`/`shutil`) e **fakes de porta** para unitário (manifesto em memória, clock fixo) | O risco real do produto é comportamento de SO (rename atômico, mtime granular, permissão, case-insensitivity); mock de `open`/`copy` testaria o mock, não o produto |
| **ADR-30** | "HD externo" nos testes é um **diretório comum em `tmp_path`** + um **FS degradado simulado** (fixture que falha escrita, FS case-insensitive, limite de tamanho, desconexão) | Não dá para plugar exFAT no CI; simular as propriedades que quebram (limite 4 GiB, colisão de caixa, I/O error) cobre o risco sem hardware |
| **ADR-31** | Cobertura mínima **85% em `core/`** (onde estão as regras) e **70% global**; cobertura não é meta em `cli/` | Exigir 100% forçaria teste de getter e de mensagem de ajuda; o que precisa de teste é a decisão copiar/pular/deletar e o cálculo de espaço |
| **ADR-32** | Testes de **crash/corrupção são de primeira classe**: matar o processo entre arquivos, truncar o `manifest.db`, apagar `.bhd/` com destino populado, `SIGINT` no meio | São exatamente os cenários que acontecem na vida real com HD removível e são os que uma suíte "feliz" nunca pega |

Plano detalhado: `backuphd-test-plan.md`.

---

## 3. Requisitos Funcionais

Coluna **Origem**: `Pedido` (pedido do usuário ou premissa A1–A10) ou
`Inferido (baseline CLI)` / `Inferido (domínio backup)` a partir de
`references/rf-nfr-baseline.md` e do padrão do domínio — revisar e remover o que
não fizer sentido.

| ID | Requisito | Critério de aceite | Origem |
|---|---|---|---|
| **RF-01** | Definir origem(ns) e destino por flags ou perfil em `bhd.toml`: `bhd run --source <p> --dest <p> [--profile <n>]` | `bhd run --profile fotos` sem `bhd.toml` → exit 11 e mensagem citando o arquivo esperado; flags sobrescrevem o perfil e o log mostra de onde veio cada valor | Pedido / A9 |
| **RF-02** | `bhd init` cria/atualiza um perfil (`--source`, `--dest`, `--name`) gravando `bhd.toml` válido e idempotente | Rodar `bhd init` duas vezes com os mesmos argumentos não duplica entradas nem quebra o TOML; `bhd.toml` resultante é lido por `bhd status --profile <n>` sem erro | Inferido (baseline CLI) |
| **RF-03** | Varrer a origem aplicando filtros: `--exclude <glob>` (repetível), `--include <glob>`, ignore de arquivos temporários (`.bhd-tmp-*`, `*.tmp`, `~$*`, `Thumbs.db`, `desktop.ini`, `$RECYCLE.BIN`, `.bhd/`) | Com `--exclude '*.bak'`, nenhum `.bak` aparece no plano nem no destino; arquivo `Thumbs.db` nunca é copiado mesmo sem filtro explícito | Pedido / Inferido (domínio backup) |
| **RF-04** | Detectar incrementalmente o que é novo, alterado, inalterado ou obsoleto, comparando origem com o manifesto do destino | Com manifesto existente, `bhd status` reporta exatamente as contagens de novos/alterados/obsoletos; alterar 1 byte em 1 arquivo de uma origem de 1.000 incrementa "alterados" em 1 e não mexe em "inalterados" | Pedido |
| **RF-05** | Copiar apenas novos e alterados, preservando a estrutura de subpastas relativa à raiz da origem | Após `run`, destino contém todos os arquivos do plano com mesmo conteúdo (hash igual) e mesma árvore de pastas; nenhum arquivo inalterado é reescrito (mtime do destino preservado) | Pedido |
| **RF-06** | Modo espelho opcional `--delete` remove do destino obsoletos, registrando cada remoção | Sem `--delete`, obsoleto permanece no destino (exit 0). Com `--delete`, o obsoleto desaparece e aparece em `deletions` do manifesto; `--dry-run --delete` lista sem apagar | Inferido (domínio backup) |
| **RF-07** | `--dry-run` produz o plano completo (mesmas contagens do run real) sem escrever nada no destino | Hash da árvore do destino (nomes+mtime+tamanho) idêntico antes e depois; nenhum arquivo `*.bhd-tmp-*` criado; `.bhd/` inalterado | Inferido (domínio backup) |
| **RF-08** | `--verify` relê cada arquivo copiado e compara hash com a origem, marcando divergência | Arquivo corrompido após cópia (fixture) causa falha de verificação, item marcado como erro e exit 40; com `--verify` ausente, o mesmo arquivo corrompido não é detectado | Inferido (domínio backup) |
| **RF-09** | Relatório final com contagens (novos, alterados, inalterados, pulados, deletados, erros), bytes copiados, duração e o manifesto em estado limpo | Ao fim de `run` bem-sucedido, última linha traz as 6 contagens e a duração; exit 0; `manifest_meta.clean_shutdown = 1` | Inferido (baseline CLI) |
| **RF-10** | Modo não-interativo: todos os parâmetros vêm de flags/`bhd.toml`; a execução nunca lê `stdin` | Rodando com `stdin` fechado (`< /dev/null` / tarefa agendada) o comando completa igual ao caso interativo, exit 0 | Inferido (baseline CLI) |
| **RF-11** | `--help` completo por comando, com exemplos de uso e lista dos códigos de saída | `bhd --help` e `bhd run --help` mostram exemplos; `bhd run --help` lista os exit codes; nenhum comando exige ler código-fonte para ser usado | Inferido (baseline CLI) |
| **RF-12** | Códigos de saída distintos por classe de erro (tabela fixa: 0,10,11,20,21,30,31,40,50,60,70,3) | Cada cenário da tabela da seção 6 produz o exit code declarado (testado na suíte de integração), nunca só 0/1 | Inferido (baseline CLI) |
| **RF-13** | Lock de destino: execução concorrente no mesmo destino é recusada | Duas instâncias simultâneas: a segunda termina com exit 21 e mensagem com PID/hora do lock; nenhum arquivo do destino é tocado pela segunda | Inferido (domínio backup) |
| **RF-14** | Retomada: reexecutar depois de interrupção/crash continua de onde parou | Interromper com Ctrl+C após copiar N de M arquivos → exit 60; reexecutar copia exatamente M−N e reusa os N já commitados (tempo total < 1,5× a execução única no fixture) | Pedido |
| **RF-15** | `bhd status` mostra origem, destino, contagens por categoria, espaço livre no destino e idade do último backup, sem copiar nada | `status` em manifesto atualizado reporta 0 novos/0 alterados e tempo decorrido desde `last_run`; árvore do destino inalterada | Inferido (baseline CLI) |
| **RF-16** | `bhd doctor` faz pré-voo: destino existe/montado, gravável, tipo de FS, espaço livre, destino dentro da origem, manifesto íntegro, colisões de nome no FS de destino | Cada falha do pré-voo produz exit 20 com uma mensagem específica e uma linha "o que fazer"; rodar `doctor` em destino saudável → exit 0 e relatório de 6 checagens | Inferido (domínio backup) |
| **RF-17** | `--json` emite um objeto JSON único e válido no `stdout` com `status`, `exit_code`, `counts`, `bytes`, `errors[]`, `plan[]` (em `--dry-run`/`status`), nada mais no `stdout` | `bhd run --dry-run --json \| python -m json.tool` valida; todo log humano vai para `stderr`; chaves do schema presentes em todas as execuções | Inferido (baseline CLI) |
| **RF-18** | `--jobs N` copia arquivos em paralelo (default 1) mantendo manifesto consistente | `--jobs 4` produz o mesmo destino final e o mesmo conjunto de entradas no manifesto que `--jobs 1`; nunca há duas escritas no mesmo arquivo | Inferido (domínio backup) |
| **RF-19** | Preservar `mtime` da origem nos arquivos copiados (quando o FS suporta) e registrar divergência tolerada no FS de destino | `mtime` do destino == origem com tolerância de 2 s em FAT/exFAT; em NTFS igual ao nanossegundo | Inferido (domínio backup) |

---

## 4. Requisitos Não Funcionais

| NFR | Descrição |
|---|---|
| **Portabilidade** | Alvos explícitos: **Windows 10/11 primeiro** (NTFS local, NTFS/exFAT no destino), **Linux e macOS suportados** quando dependem só da stdlib. Nenhuma API específica de SO fora de `backuphd/infra/` (sem `ctypes`/`win32` no núcleo); CI roda a suíte em Windows e Linux (ADR-07). |
| **Instalação / distribuição** | `uv tool install .` ou `pipx install .` (ADR-28) com entry point `bhd`; instalação não requer rede em runtime e não precisa de privilégio de administrador. `bhd --version` reporta versão do pacote e versão do schema do manifesto. |
| **Dependências** | Zero dependência de runtime (ADR-04); import de qualquer coisa fora da stdlib em `core/` ou `infra/` é falha de CI. |
| **Idempotência** | Duas execuções consecutivas com a mesma origem e destino: a segunda copia 0 bytes, deleta 0 arquivos e deixa o manifesto com as mesmas contagens de arquivos; rodar `run` duas vezes nunca corrompe o manifesto nem duplica entradas. |
| **Saída máquina-legível** | `--json` (contrato estável, chaves documentadas na seção 6) e `--quiet` (nenhum `stdout`, só exit code); `stdout` nunca mistura log humano e JSON; nenhuma barra de progresso quando o destino de `stderr` não é TTY (ADR-15). |
| **Previsibilidade destrutiva** | Nenhuma operação destrutiva sem flag explícita (ADR-21); `--dry-run` não escreve nem em `--delete`; nenhuma escrita fora do destino e de `<destino>/.bhd/`. |
| **Segurança / privacidade** | 100% offline: nenhuma conexão de rede, telemetria ou chamada a serviço externo (verificável por teste que falha se `socket.socket` for chamado durante `run`). Sem IA/LLM: nenhum dado sai da máquina. Manifesto não guarda conteúdo de arquivo, só metadados e hash. |
| **Resiliência** | Crash/Kill/Ctrl+C em qualquer ponto não deixa arquivo parcial no destino visível (`.bhd-tmp-*` é removido no replay) nem manifesto inconsistente (`PRAGMA integrity_check` ok e `clean_shutdown` honesto). I/O transitório tem retry com backoff (ADR-26). |
| **Observabilidade** | Log de execução em `<destino>/.bhd/logs/bhd-<AAAAMMDD-HHMMSS>.log` com uma linha por item (`ACAO path bytes ms resultado`) e rotação retendo os últimos 20 arquivos; `--verbose` adiciona detalhe de diff/hash. |
| **Desempenho** | Origem de 50.000 arquivos / 100 GB em HD USB 3.0: planejamento (`--dry-run`) ≤ 90 s sem copiar bytes; segunda execução incremental (nada mudou) ≤ 60 s; vazão de cópia ≥ 60% da vazão de `xcopy /E` para arquivos > 10 MB no mesmo hardware. |
| **Consumo de recursos** | Memória residente ≤ 200 MB com 50.000 arquivos (planejamento em streaming, nunca carrega todos os stamps e o manifesto inteiro de uma vez) e independente do tamanho do arquivo (cópia em blocos de 1 MiB). |
| **Concorrência** | Um escritor por destino (lock, ADR-22) e `--jobs` sem corrida: nenhuma escrita de manifesto fora da thread coordenadora; nenhum arquivo copiado por duas threads. |
| **Compatibilidade de nomes** | Pré-voo detecta pares de caminhos que só diferem por caixa quando o FS de destino é case-insensitive, e nomes inválidos no destino (`:`, `*`, `?`, `"`, `<`, `>`, `|`, `\0`, trailing dot/space) → erro do item com exit 3 e mensagem citando o nome, nunca cópia silenciosamente renomeada. |
| **Caminhos longos** | Caminho de destino > 259 caracteres em Windows sem long paths habilitado → erro claro com a instrução de habilitação, sem `MAX_PATH` truncado silenciosamente. |
| **Manutenibilidade** | `core/` sem I/O direto (recebe `Protocols`), PEP 8, `ruff` limpo, `mypy --strict` em `core/`, docstring de contrato em todo método central da seção 8; toda regra da seção 5 mapeada para ao menos um teste do `backuphd-test-plan.md`. |
| **Espaço em disco** | Nunca encher o destino: aborta o pré-voo se `livre < pendente + max(1%, 100 MiB)`; reserva de espaço verificada durante a cópia a cada 200 MiB e aborta com exit 31 antes do `ENOSPC` acontecer. |

---

## 5. Regras de Negócio e Casos de Borda

### Regras de Negócio

| Regra | Descrição | Origem |
|---|---|---|
| **RN-01** | O conjunto (origem, destino, manifesto) é tratado como unidade: se o manifesto diz que um caminho está no destino e ele não está, o arquivo é **re-copiado** (nunca considerado presente). | Inferido (domínio backup) |
| **RN-02** | Destino igual à origem ou subpasta da origem é erro fatal de pré-voo (exit 20); destino que é ancestral da origem é permitido, com aviso e sem `--delete` implícito. | Inferido (domínio backup) |
| **RN-03** | Padrão é **nunca deletar**; `--delete` é opt-in, registra toda remoção em `deletions` e é inibido em `--dry-run` (só lista). | Pedido / ADR-21 |
| **RN-04** | Manifesto ausente em destino já populado → primeira execução **avisada** (ADR-03), nunca deleta, e marca `adopted: true` no manifesto (arquivos não rastreados detectados por varredura do destino). | Inferido |
| **RN-05** | Mudança de algoritmo de hash ou de `schema_version` incompatível invalida o manifesto: a execução exige `--rebuild` e re-hasheia tudo, sem deletar nada. | Inferido |
| **RN-06** | Arquivo da origem maior que o limite do FS de destino (exFAT/FAT32: 4 GiB − 1) → item marcado `ERROR_SIZE_LIMIT`, execução continua, exit 3; nunca truncar. | Inferido (domínio backup) |
| **RN-07** | Symlink: não seguir e não copiar por padrão, registrando `SKIPPED_SYMLINK` no relatório (ADR-25). | Inferido |
| **RN-08** | `mtime` preservado com tolerância de 2 s em FS cuja granularidade é grosseira (FAT) e tolerância 0 em NTFS/ext4/APFS; divergência acima da tolerância re-copia o arquivo na próxima execução. | Inferido |
| **RN-09** | O manifesto só é considerado válido se `PRAGMA integrity_check` retorna `ok` **e** a última execução marcou `clean_shutdown = 1`; senão a execução entra em **modo reparação** (varre o destino, reconcilia, avisa, não deleta). | Inferido |
| **RN-10** | Um item só é considerado copiado depois de `os.replace` + commit da transação no manifesto; arquivos `.bhd-tmp-*` são lixo e são removidos no início de qualquer execução (com aviso se sobraram). | Inferido |
| **RN-11** | O destino é tratado como **somente-escrita-por-esta-ferramenta dentro de `.bhd/`, e nunca exclusivo fora dele**: se o usuário escreveu um arquivo no destino que a origem não tem, `--delete` o remove (é o espelho), mas o relatório lista o que removeu. | Inferido |
| **RN-12** | Filtros: `--include` restringe o universo e `--exclude` remove dele; `--exclude` ganha de `--include` em caso de sobreposição, e arquivos de sistema da lista fixa (RF-03) nunca entram. | Inferido (baseline CLI) |
| **RN-13** | O exit code final é o **pior** código entre os itens (ordem de gravidade: 70 > 50 > 40 > 31 > 30 > 21 > 20 > 11 > 10 > 3 > 0); execução com erros parciais termina em 3, nunca em 0. | Inferido (baseline CLI) |

### Casos de Borda

| ID | Cenário | Comportamento esperado |
|---|---|---|
| **CB-01** | HD externo é desconectado no meio da cópia | Retry com backoff (3 tentativas); esgotado → aborta com exit 30, manifesto consistente com `clean_shutdown = 0`, mensagem "destino indisponível em <caminho>; reconecte e rode novamente para retomar". Nenhum `.bhd-tmp-*` visível como arquivo final. |
| **CB-02** | Arquivo alterado na origem **durante** a varredura (stamp lido, conteúdo mudou antes da cópia) | Antes de copiar, re-verifica `(tamanho, mtime)`; se mudou, re-hasheia e copia a versão nova; registra `STALE_RESTAT` no `--verbose`. Nunca copia conteúdo inconsistente silenciosamente. |
| **CB-03** | Arquivo desaparece entre o planejamento e a cópia | Item vira `SKIPPED_VANISHED`, entra em `errors[]` como aviso, **não** aborta a execução e **não** gera deleção no destino com `--delete`. |
| **CB-04** | Destino é FAT32/exFAT e a origem tem arquivo de 6 GiB | Pré-voo detecta limite do FS e marca o item `ERROR_SIZE_LIMIT` antes de copiar 1 byte; execução continua nos demais; exit 3; relatório cita o arquivo e o limite de 4 GiB. |
| **CB-05** | Origem tem `README.md` e `readme.md`; destino é case-insensitive | `bhd doctor` e o pré-voo do `run` detectam a colisão (que só existe no destino), listam os dois caminhos e abortam o par com exit 3 (os demais itens são copiados); nunca sobrescrevem um pelo outro. |
| **CB-06** | Nome de arquivo com caractere inválido no destino (`relatório:2026.pdf`) | Item `ERROR_INVALID_NAME` com exit 3, mensagem com o nome ofensor e o caractere; nenhum arquivo renomeado automaticamente. |
| **CB-07** | Caminho de destino > 259 caracteres no Windows sem long paths | Erro `E_PATH_TOO_LONG` apontando o caminho, o comprimento e a instrução de habilitação; exit 3; nenhuma cópia truncada. |
| **CB-08** | `manifest.db` corrompido (corte de energia, HD puxado) | `integrity_check` falha → modo reparação (RN-09): varre o destino, reconcilia por tamanho/mtime, avisa "manifesto reconstruído: N arquivos adotados, M divergentes recopiados", exit 0 se o reparo foi completo e não houve mais nada a fazer; **nunca** deleta no modo reparação. |
| **CB-09** | Destino populado, `.bhd/` apagado (usuário fez) | Detecta manifesto ausente com destino não-vazio: adota os arquivos existentes (`adopted: true`), recopia só o que divergir, avisa que o histórico foi perdido; sem `--delete` não remove nada. |
| **CB-10** | HD enche (`ENOSPC`) durante a cópia | Cópia em blocos detecta `ENOSPC`, remove o `.bhd-tmp-*` do item, marca `ERROR_NO_SPACE`, aborta a execução com exit 31 e mensagem com bytes faltantes estimados; manifesto consistente com os itens já commitados. |
| **CB-11** | Arquivo da origem sem permissão de leitura | `ERROR_PERMISSION` no item, execução continua, exit 3; mensagem com caminho e dica (rodar com permissão/acrescentar `--exclude`). |
| **CB-12** | Arquivo em uso no Windows (`WinError 32`) | 3 tentativas com backoff curto (0,5 s); persistindo, `SKIPPED_LOCKED`, continua, exit 3; na próxima execução o arquivo é re-tentado automaticamente (não fica marcado como "copiado"). |
| **CB-13** | Relógio do sistema atrasado/adiantado (mtime no futuro) | `mtime` futuro é aceito como metadado mas registrado em `--verbose`; nunca dispara deleção; execução bem-sucedida não é impedida por isso. |
| **CB-14** | Origem é pasta vazia (ou só tem arquivos excluídos) | Plano vazio, relatório "nada a fazer (0 arquivos)", exit 0, manifesto atualizado com a execução registrada; com `--delete` e manifesto anterior, arquivos obsoletos são removidos e listados. |
| **CB-15** | Duas execuções agendadas se sobrepõem | Segunda recebe exit 21, mensagem com PID/host/hora do lock e o comando de diagnóstico (`bhd status`); nenhuma escrita no destino; lock órfão (PID morto) é roubado com aviso e registrado no log. |
| **CB-16** | Manifesto criado por versão mais nova do `bhd` (`schema_version` maior) | Recusa rodar: exit 50, mensagem "manifesto versão X, esta ferramenta suporta até Y; atualize o `bhd` ou use outro destino"; nada é escrito. |
| **CB-17** | Usuário roda `--delete` na primeira execução de um perfil, sem manifesto | Inibido por segurança: deleta 0 arquivos, avisa que `--delete` exige manifesto prévio e um `--dry-run` aprovado; exit 0 com aviso (ou 10 se `--strict-delete`), nunca apaga por ausência de referência. |
| **CB-18** | Origem e destino estão no mesmo disco físico | Funciona, mas `doctor`/`run` emitem aviso "origem e destino no mesmo volume: não protege contra falha do disco"; sem `--delete` o comportamento não muda. |
| **CB-19** | Dois arquivos idênticos no destino (mesmo hash, caminhos diferentes) | Ambos são copiados normalmente (sem deduplicação em v1) e ambos aparecem no manifesto; dedupe está fora de escopo (seção 1). |
| **CB-20** | `--jobs 4` e dois itens do plano apontando para o mesmo caminho relativo (origens duplicadas no mesmo perfil) | Pré-voo detecta destino relativo duplicado entre origens do perfil e aborta a configuração com exit 11 antes de copiar, citando o perfil e os dois caminhos de origem. |

---

## 6. Design e UX

A interface é o terminal, e o tom é o de uma ferramenta de manutenção
**conservadora e legível em log**: nada de cor que carregue informação sozinha
(cor é reforço, sempre acompanhada de palavra), nada de mensagem de sucesso
efusiva, e a regra de ouro de que a linha mais importante é a que diz **o que vai
acontecer antes de acontecer**. O contrato de saída tem duas caras: humana
(barra de progresso, tabela de plano, bloco de resumo, mensagens de erro em
pt-BR com uma linha "o que fazer") e máquina (`--json` com objeto único no
`stdout`, códigos de erro estáveis em inglês), com o `stderr` sendo o único lugar
onde texto humano aparece em modo JSON. Códigos de saída são parte da UX, não
detalhe de implementação: são a única saída da ferramenta quando ela é chamada
por uma tarefa agendada.

Plano detalhado e autoexecutável: `backuphd-design-ux.md`.

---

## 7. Arquitetura

```
backuphd/                     # raiz do repositório
├── src/backuphd/             # pacote instalável
│   ├── cli/                  # parsing, subcomandos e apresentação (humana/JSON)
│   ├── core/                 # regras puras: varredura, filtros, diff, plano, políticas
│   ├── infra/                # adaptadores de SO: SQLite, hashing, I/O atômico, lock, probe
│   └── py.typed              # marca o pacote como tipado
├── tests/                    # unit, integration, e2e, fixtures de FS degradado
├── docs/                     # esta spec e os planos separados
└── pyproject.toml            # PEP 621: metadata, entry point, deps de dev, config de ruff/mypy/pytest
```

Árvore de arquivos detalhada (arquivo por arquivo): ver
`backuphd-code-model.md`.

| Parte | Depende de | Não deve depender de |
|---|---|---|
| `cli/` | `core/`, `infra/` | — (é a raiz de composição; pode importar todos) |
| `core/` | apenas `typing`, `dataclasses`, `enum` e os `Protocols` de `core/ports.py` | `infra/`, `cli/`, `os`/`shutil`/`sqlite3` diretamente, `pathlib.Path` do FS real além de strings/objetos de valor |
| `infra/` | `core/` (implementa os `Protocols`), stdlib de SO (`os`, `sqlite3`, `hashlib`, `shutil`, `time`) | `cli/` — adaptador que conhece a casca impede reuso e testabilidade |
| `tests/` | `core/`, `infra/`, `cli/` | — |

Regra verificável por inspeção: nenhum `import os`, `import shutil`,
`import sqlite3` dentro de `src/backuphd/core/`; nenhum `import` de
`src/backuphd/cli/` dentro de `src/backuphd/infra/`. Ambos os casos falham em
teste de arquitetura (`pytest` com leitura de AST), não só na revisão.

---

## 8. Modelagem de Código

Paradigma **orientado a objetos com núcleo funcional**: `dataclasses` congeladas
como objetos de valor, serviços sem estado guardado (recebem dependências no
construtor) e `Protocol` só nas fronteiras onde existe variação real (manifesto,
hashing, relator, clock, probe de destino, I/O de arquivo) — nada de interface
para tudo. Tipagem obrigatória: `mypy --strict` em `core/`, anotações completas
em todas as assinaturas públicas, `from __future__ import annotations` em todo
módulo. PEP 8 via `ruff format`. Segue **DIP** (núcleo depende das abstrações de
`ports.py`, nunca de `SqliteManifestStore`/`os`) e **ISP** (protocolo de
manifesto expõe leitura/escrita de item e execução, não um "DB genérico").

Plano detalhado e autoexecutável: `backuphd-code-model.md`.

---

## 9. Modelagem de Dados

Persistência própria é o **manifesto**: um banco **SQLite** de arquivo único em
`<destino>/.bhd/manifest.db`, com metadados de schema, origens registradas,
uma linha por arquivo conhecido no destino, histórico de execuções, erros e log
de deleções. Normalização pragmática (3FN onde ajuda, `roots` separada para não
repetir caminho absoluto por arquivo; deliberadamente desnormalizado em
`files.hash` + `files.state`, porque consulta de diff é o caminho quente). Config
(`bhd.toml`) e logs **não** são banco: config é TOML do usuário, log é arquivo
texto. Migrações são versionadas por `schema_version` com passos sequenciais
idempotentes, sem downgrade.

Plano detalhado e autoexecutável: `backuphd-data-model.md`.

---

## 10. Estratégia de Entregas por Fases (Milestones)

Cada marco entrega algo que o usuário **roda e vê**. Marcos 1–2 são o produto
mínimo útil (planejar e copiar incremental); 3–4 são o que separa "funciona" de
"confio meu HD a isso"; 5–6 são automação e endurecimento.

### Marco 1 — Pré-voo e plano (dry-run confiável)

**O que o usuário vê:**
```bash
bhd run --source "D:\Fotos" --dest "E:\backup" --dry-run
# → PLANO   destino: E:\backup
#   novos 1204, alterados 37, obsoletos 12, inalterados 0, pulados 3
#   a copiar: 12,4 GiB  a remover: 210 MiB (--delete desligado, nada será removido)
# → exit 0; E:\backup permanece byte a byte igual ao estado anterior
```

**Comando de verificação:**
```bash
pytest tests/integration/test_plan_dry_run.py tests/unit/test_differ.py -q
```

**Critério de aceite:**
- Árvore do destino (nomes, tamanhos, mtime) idêntica antes e depois do `--dry-run`.
- Contagens do plano conferem com o fixture de 1.204/37/12 arquivos, arquivo a arquivo.
- `bhd run --dest E:\backup` sem origem em nenhum lugar → exit 10 com mensagem de uso.
- `bhd doctor` em destino saudável → exit 0 com as 6 checagens; em destino que é subpasta da origem → exit 20.

**Planos referenciados:** Etapas 1–3 de `backuphd-code-model.md` + Etapa 1 de `backuphd-data-model.md` + casos T-01…T-08 de `backuphd-test-plan.md` + Etapas 1–2 de `backuphd-design-ux.md`

**Arquivos criados:**
```
pyproject.toml
src/backuphd/__init__.py
src/backuphd/py.typed
src/backuphd/core/{models.py,errors.py,filters.py,scanner.py,differ.py,planner.py,ports.py}
src/backuphd/infra/{clock.py,hashing.py,manifest_sqlite.py,migrations.py,diskprobe.py}
src/backuphd/cli/{main.py,parser.py}
src/backuphd/cli/commands/{run_cmd.py,doctor_cmd.py,status_cmd.py,init_cmd.py}
src/backuphd/cli/reporting/{human.py,json_out.py}
tests/unit/test_differ.py
tests/integration/test_plan_dry_run.py
```

**Armadilha conhecida:** sem manifesto existente, o "primeiro plano" tem que
cobrir o caso de destino **já populado** (CB-09) sem transformar isso em deleção
— é tentador implementar "destino tem arquivos e não conheço = sobrescrevo
tudo"; RN-01 e RN-04 proíbem.

### Marco 2 — Backup incremental real com manifesto

**O que o usuário vê:**
```bash
bhd run --source "D:\Fotos" --dest "E:\backup"
# → [████████░░] 812/1241  8,1 GiB  ETA 00:02:10
# → copiados 1241 (12,4 GiB) em 06:12 · erros 0 · exit 0
bhd run --source "D:\Fotos" --dest "E:\backup"      # segunda execução
# → nada a fazer: 0 novos, 0 alterados, 1241 inalterados (3,1 s) · exit 0
```

**Comando de verificação:**
```bash
pytest tests/integration/test_incremental_second_run.py -q
```

**Critério de aceite:**
- Conteúdo e `mtime` de todos os arquivos do destino iguais aos da origem (tolerância de 2 s no fixture exFAT).
- Segunda execução copia 0 bytes e termina em ≤ 60 s para 50.000 arquivos no fixture (`pytest -m perf`).
- `manifest_meta.clean_shutdown = 1` e `PRAGMA integrity_check` = `ok` ao final.
- Nenhum arquivo `*.bhd-tmp-*` no destino após execução bem-sucedida.

**Planos referenciados:** Etapas 4–5 de `backuphd-code-model.md` + Etapas 2–3 de `backuphd-data-model.md` + casos T-09…T-16 de `backuphd-test-plan.md` + Etapa 3 de `backuphd-design-ux.md`

**Arquivos criados:**
```
src/backuphd/core/{executor.py,verifier.py,policy.py}
src/backuphd/infra/atomic_io.py
tests/integration/test_incremental_second_run.py
tests/integration/test_verify_post_copy.py
```

**Armadilha conhecida:** commit do manifesto **depois** de cada arquivo, não no
fim — sem isso a retomada do Marco 3 não existe e o `--verify` de um arquivo
ruim perde o rastro dos anteriores.

### Marco 3 — Retomada, lock, concorrência e espelho

**O que o usuário vê:**
```bash
bhd run --source "D:\Fotos" --dest "E:\backup"   # Ctrl+C no item 300
# → interrompido: 300 copiados e registrados; rode o mesmo comando para retomar · exit 60
bhd run --source "D:\Fotos" --dest "E:\backup"
# → retomando de execução anterior: 0 novos, 941 pendentes
bhd run --source "D:\Fotos" --dest "E:\backup" &  # segunda instância
# → já existe execução em andamento neste destino (pid 8124, desde 14:02) · exit 21
bhd run --source "D:\Fotos" --dest "E:\backup" --delete --dry-run
# → removeria 12 arquivos obsoletos (210 MiB); nada foi removido
```

**Comando de verificação:**
```bash
pytest tests/integration/test_resume_lock_delete.py tests/e2e/test_interrupt_resume.py -q
```

**Critério de aceite:**
- Após `SIGINT`, nenhum `.bhd-tmp-*` final e manifesto com os 300 itens commitados.
- Reexecução copia exatamente os 941 restantes; total de bytes copiados == tamanho da origem.
- Duas instâncias simultâneas: a segunda sai com 21 e não modifica o destino (hash da árvore igual).
- `--delete` sem manifesto → 0 remoções e aviso (CB-17); com manifesto → remoções listadas em `deletions`.
- `--jobs 4` produz destino e manifesto idênticos a `--jobs 1` (comparação de hash dos dois manifestos normalizada).

**Planos referenciados:** Etapas 5–6 de `backuphd-code-model.md` + Etapa 3 de `backuphd-data-model.md` + casos T-17…T-25 de `backuphd-test-plan.md`

**Arquivos criados:**
```
src/backuphd/infra/{locking.py,retry.py}
tests/integration/test_resume_lock_delete.py
tests/e2e/test_interrupt_resume.py
```

**Armadilha conhecida:** `--jobs > 1` + lock + retomada interagem: a thread que
falha não pode commitar o item como sucesso, e a coordenadora precisa esperar as
threads em voo antes de gravar `clean_shutdown`. Resolver com fila de resultados
consumida pela thread principal (seção 8).

### Marco 4 — Vida real: HD grande, FS estranho e desconexão

**O que o usuário vê:**
```bash
bhd doctor --dest "E:\backup"
# → destino E:\backup ok (exFAT, 1,8 TiB livres, gravável)
#   aviso: exFAT limita arquivo a 4 GiB — 1 arquivo da origem excede (D:\isos\imagem.iso 6,2 GiB)
# → exit 0
bhd run --source "D:\Fotos" --dest "E:\backup"   # cabo puxado no meio
# → destino indisponível em E:\backup; reconecte e rode novamente para retomar · exit 30
```

**Comando de verificação:**
```bash
pytest tests/integration/test_degraded_fs.py tests/integration/test_disconnect.py -q
```

**Critério de aceite:**
- Arquivo de 6 GiB em destino exFAT simulado → `ERROR_SIZE_LIMIT`, demais copiados, exit 3.
- Colisão de caixa (CB-05) detectada no pré-voo com os dois caminhos listados.
- Desconexão simulada: exit 30, `clean_shutdown = 0`, retomada posterior completa o backup sem recopiar o que já estava commitado.
- `ENOSPC` → exit 31, `.bhd-tmp-*` do item removido, manifesto íntegro (CB-10).
- Manifesto truncado → modo reparação sem deleção (CB-08).

**Planos referenciados:** Etapa 6 de `backuphd-code-model.md` + Etapa 4 de `backuphd-data-model.md` + casos T-26…T-33 de `backuphd-test-plan.md`

**Arquivos criados:**
```
tests/fixtures/degraded_fs.py
tests/integration/test_degraded_fs.py
tests/integration/test_disconnect.py
```

**Armadilha conhecida:** probe de FS/limite de tamanho é o único código
realmente específico de SO; mantenha-o atrás do `DestinationProbe` e com um
fake nos testes — não deixe `os.statvfs`/`GetVolumeInformation` vazar para o
`core/`.

### Marco 5 — Automação: perfis, JSON, instalação e log

**O que o usuário vê:**
```bash
bhd init --name fotos --source "D:\Fotos" --dest "E:\backup"
# → perfil 'fotos' gravado em C:\Users\HIGO\.config\backuphd\bhd.toml
bhd status --profile fotos --json | python -m json.tool | head -12
# → { "status": "ok", "exit_code": 0, "counts": {...}, "bytes": {...}, "last_run": "2026-10-15T22:14:03-03:00" ... }
uv tool install .
bhd run --profile fotos --quiet ; echo $LASTEXITCODE
# → 0
```

**Comando de verificação:**
```bash
pytest tests/integration/test_json_contract.py tests/integration/test_config_profiles.py tests/e2e/test_scheduled_task.py -q
```

**Critério de aceite:**
- `--json` sempre valida e sempre tem as chaves obrigatórias do contrato, em todas as saídas (sucesso, aviso, erro).
- `--json` não imprime nada além do objeto no `stdout`; log/progresso só em `stderr` ou no arquivo de log.
- Execução com `stdin` fechado e sem TTY completa igual ao caso interativo (RF-10).
- `bhd.toml` manual malformado → exit 11 com linha/coluna do erro; flags sobrescrevem perfil.
- `uv tool install .` seguido de `bhd --version` funciona em ambiente limpo (CI).

**Planos referenciados:** Etapa 7 de `backuphd-code-model.md` + casos T-34…T-41 de `backuphd-test-plan.md` + Etapas 4–5 de `backuphd-design-ux.md`

**Arquivos criados:**
```
src/backuphd/infra/config_toml.py
src/backuphd/cli/reporting/progress.py
tests/integration/test_json_contract.py
tests/integration/test_config_profiles.py
tests/e2e/test_scheduled_task.py
```

**Armadilha conhecida:** o idioma da mensagem humana (pt-BR) e as chaves JSON
(inglês) precisam nascer separados no código — se o JSON for montado a partir da
string formatada, RF-17 quebra na primeira melhoria de mensagem.

### Marco 6 — Endurecimento e release 1.0

**O que o usuário vê:**
```bash
pytest -q                      # suíte inteira verde em Windows e Linux (CI)
bhd run --profile fotos --verbose
# → log detalhado por item em E:\backup\.bhd\logs\bhd-20261016-221403.log
bhd --version
# → bhd 1.0.0 (manifest schema 1, python 3.11.9)
```

**Comando de verificação:**
```bash
pytest -q --cov=backuphd --cov-report=term-missing && ruff check . && mypy --strict src/backuphd/core
```

**Critério de aceite:**
- Cobertura ≥ 85% em `core/` e ≥ 70% global.
- Todos os cenários de crash/corrupção (CB-08, CB-09, CB-10) cobertos por teste automatizado.
- `ruff` limpo e `mypy --strict` limpo em `core/`.
- Checklist final da skill satisfeito: 10 seções presentes, todo RF/NFR/RN/CB com critério, todo caso de teste rastreando origem, 4 planos separados coerentes com a spec.
- `README.md` com instalação, os 4 comandos e a tabela de exit codes.

**Planos referenciados:** Etapa 8 de `backuphd-code-model.md` + Etapa 5 de `backuphd-data-model.md` + casos T-42…T-51 de `backuphd-test-plan.md`

**Arquivos criados:**
```
README.md
tests/{test_architecture_imports.py,test_privacy_no_socket.py}
tests/fixtures/corrupt_manifest.py
.github/workflows/ci.yml
```

**Armadilha conhecida:** o teste de privacidade ("nenhum socket no `run`") é o
que garante o "nada de IA / nada de rede" pedido; se ele não existir, uma
dependência futura pode reintroduzir rede sem ninguém notar.

### Resumo

| Marco | O que entrega | Comando de verificação | Dias |
|---|---|---|---|
| 1 | Pré-voo (`doctor`) + plano com `--dry-run` e exit codes | `pytest tests/integration/test_plan_dry_run.py tests/unit/test_differ.py -q` | 2 |
| 2 | Cópia incremental real + manifesto + `--verify` | `pytest tests/integration/test_incremental_second_run.py -q` | 3 |
| 3 | Retomada, lock, `--jobs`, espelho `--delete` | `pytest tests/integration/test_resume_lock_delete.py tests/e2e/test_interrupt_resume.py -q` | 3 |
| 4 | FS degradado: exFAT/FAT32, colisão de caixa, desconexão, `ENOSPC` | `pytest tests/integration/test_degraded_fs.py tests/integration/test_disconnect.py -q` | 3 |
| 5 | Perfis/`bhd.toml`, `--json`, `--quiet`, progresso, instalação, log | `pytest tests/integration/test_json_contract.py tests/integration/test_config_profiles.py tests/e2e/test_scheduled_task.py -q` | 2 |
| 6 | Endurecimento, cobertura, CI, README, release 1.0 | `pytest -q --cov=backuphd && ruff check . && mypy --strict src/backuphd/core` | 2 |

---

## Planos separados da entrega

| Arquivo | Cobre | Seções de origem |
|---|---|---|
| `backuphd-spec.md` (este) | Visão, ADRs, RF, NFR, Regras/Casos de Borda, resumo de Design/UX, Arquitetura, resumo de Código e Dados, Milestones | 1–5, 7, 10 (+ resumos de 6, 8, 9) |
| [`backuphd-design-ux.md`](backuphd-design-ux.md) | Wireframes de terminal (help, doctor, plano, progresso, resumo, erro), fluxos de uso, contrato de saída, tabela de exit codes, etapas visuais | 6 |
| [`backuphd-code-model.md`](backuphd-code-model.md) | Árvore de arquivos detalhada, Protocols, classes, métodos centrais, patterns, ordem de implementação | 8 |
| [`backuphd-data-model.md`](backuphd-data-model.md) | Schema do manifesto em SQLite, relações, índices, migrações, ordem de implementação | 9 |
| [`backuphd-test-plan.md`](backuphd-test-plan.md) | Casos rastreando RF/NFR/RN/CB/método, fixtures de FS degradado, ordem de implementação | 2.8 + seção 5 |

Ordem de implementação entre planos (dados → código → design/UX → testes) é
resolvida pelos Marcos 1–6 da seção 10, não por leitura linear dos arquivos.
