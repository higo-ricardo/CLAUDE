# SPEC — bkinc (backup incremental em CLI Python, zero dependências de runtime)

> **Suposições assumidas (sem usuário interativo nesta execução).** A entrevista
> da skill (etapa 1) foi respondida por inferência, e todas as respostas abaixo
> estão marcadas no corpo da spec como **(pedido)** ou **(inferido)**:
> 1. **Nome do projeto:** `bkinc` (abreviação de *backup incremental CLI*).
> 2. **Objetivo:** copiar pastas de uma máquina local para um HD externo,
>    reaproveitando o estado da execução anterior para copiar só o que mudou.
> 3. **Tecnologias já decididas:** Python 3.11+; sem IA, sem LLM, sem rede.
> 4. **Tipo de projeto:** CLI (não é web app, não é API, não é PWA).
> 5. **IA/LLM:** **nenhuma** — nenhum provedor, SDK ou agente entra na stack.
> 6. **Interface visual:** não há telas; a superfície é o terminal (ver Seção 6).
> 7. **SO alvo:** Windows, macOS e Linux (HD externo compartilhado entre eles).
> 8. **Escopo desta entrega:** apenas a **spec** — a implementação vem depois.

`bkinc` é uma ferramenta de linha de comando em Python que faz **backup
incremental** de uma ou mais pastas locais para um HD externo, comparando cada
arquivo com o estado registrado na execução anterior e copiando apenas o que é
novo ou mudou. Roda 100% offline e **sem depender de bibliotecas de terceiros**
em tempo de execução: toda a inteligência fica sobre a biblioteca padrão do
Python. A peça central da arquitetura é um **catálogo SQLite gravado no próprio
destino** (`<destino>/.bkinc/catalog.db`), que guarda o índice do último
snapshot e a *journal* de execuções; é ele que transforma "copiar tudo de novo"
em "copiar só o delta" e que permite rodar de qualquer máquina que enxergue a
mesma unidade. Por isso a cópia em si fica em layout espelhado
(`<destino>/data/<source_id>/...`), legível e restaurável **mesmo sem a
ferramenta** — o catálogo é otimização e histórico, nunca a única fonte de
verdade dos dados.

---

## Sumário

- [bkinc (backup incremental em CLI Python, zero dependências de runtime)](#spec--bkinc-backup-incremental-em-cli-python-zero-dependências-de-runtime)
- [1. Visão](#1-visão)
- [2. ADRs (Decisões de Arquitetura por Etapa)](#2-adrs-decisões-de-arquitetura-por-etapa)
  - [2.1 Onboarding](#21-onboarding) · [2.2 Setup Inicial](#22-setup-inicial) · [2.3 Componentes](#23-componentes) · [2.4 Frontend](#24-frontend) · [2.5 Backend](#25-backend) · [2.6 API](#26-api-se-necessário) · [2.7 Configurações de PWA](#27-configurações-de-pwa) · [2.8 Testes](#28-testes)
- [3. Requisitos Funcionais](#3-requisitos-funcionais)
- [4. Requisitos Não Funcionais](#4-requisitos-não-funcionais)
- [5. Regras de Negócio e Casos de Borda](#5-regras-de-negócio-e-casos-de-borda)
- [6. Design e UX](#6-design-e-ux)
- [7. Arquitetura](#7-arquitetura)
- [8. Modelagem de Código](#8-modelagem-de-código)
- [9. Modelagem de Dados](#9-modelagem-de-dados)
- [10. Estratégia de Entregas por Fases (Milestones)](#10-estratégia-de-entregas-por-fases-milestones)

---

## 1. Visão

### Problema

Quem guarda dados importantes em disco interno e faz backup "manual" arrastando
pastas para o HD externo paga dois preços: **tempo** (recopia gigabytes que
nunca mudaram, transformando um backup diário em um evento de horas) e
**confiabilidade** (não sabe o que realmente foi copiado, não detecta arquivo
truncado no meio da cópia, e sobrescreve um backup bom com um estado ruim). As
ferramentas prontas que resolvem isso (rsync, robocopy, restic, Duplicati) ou
exigem sintaxe difícil de lembrar e flags perigosas, ou trazem repositório
próprio que não é navegável a olho nu, ou dependem de instalação pesada. Este
projeto existe para um caso estreito e explícito: **um comando, um HD externo,
delta copiado, resultado auditável**.

### Escopo

**Entra nesta versão (v1):**
- Comando `backup` para uma ou mais pastas de origem → uma unidade de destino.
- Detecção de mudança incremental por tamanho + mtime, com verificação por hash
  sob demanda (`--verify-hash`).
- Catálogo SQLite no destino, com histórico de execuções e indexação por origem.
- `--exclude` por padrão glob, `--dry-run`, `--delete` (opt-in), `--json`,
  `--quiet`, `--verbose`.
- `status` (o que o catálogo sabe), `verify` (integridade dos arquivos no
  destino) e `restore` (trazer de volta para uma pasta).
- Retomada após interrupção, escrita atômica e lock contra execução concorrente.
- Distribuição via `pipx`/`pip` e binário único opcional (PyInstaller).

**Fica explicitamente fora (não-objetivo desta versão):**
- Qualquer componente de IA/LLM/agente, embeddings, classificação automática de
  arquivos ou "assistente" de qualquer tipo.
- Rede: sincronização para nuvem, cliente/servidor, SSH/rsync remoto, telemetria.
- Backup contínuo/agendado (daemon) — nesta versão o usuário executa o comando.
- Deduplicação por chunk/content-defined-chunking e compressão de conteúdo.
- Criptografia em repouso e gestão de senha.
- Interface gráfica, TUI de tela cheia ou servidor local.
- Versionamento de múltiplas gerações do mesmo arquivo (v1 mantém a última
  versão boa + histórico de metadados da execução; gerações ficam para a v2).

### Usuários

- **Usuário técnico individual (persona principal):** mantém pastas de trabalho
  (projetos, fotos, documentos) no computador e faz backup para um HD externo.
  Executa `bkinc backup` manualmente — talvez de um atalho ou script. Precisa
  ver, ao final, **quantos arquivos foram copiados e quantos foram pulados por já
  estarem iguais**, e precisa conseguir interromper e retomar sem corromper nada.
- **Usuário operador de script/agendador (persona secundária):** chama a
  ferramenta de dentro de um `.bat`/`.sh`/cron e não quer ler texto humano.
  Precisa de `--json`, `--quiet` e de **códigos de saída distintos por classe de
  erro** para decidir o que fazer a seguir.
- **Usuário recuperador (persona terciária):** perdeu o disco interno e quer os
  arquivos de volta. Executa `bkinc restore` sem conhecer a ferramenta e espera
  um caminho direto — ou simplesmente abre `<destino>/data/...` no explorador de
  arquivos e copia à mão, porque o layout é espelhado e legível.

---

## 2. ADRs (Decisões de Arquitetura por Etapa)

Fonte única das decisões estruturais. Regra: só entra aqui o que tinha mais de
uma alternativa razoável. O resto da spec implementa; se algo contradiz um ADR,
o ADR vence ou precisa ser reescrito.

### 2.1 Onboarding

Primeira experiência: como o usuário sai de "nunca rodei" para "backup feito",
sem wizard interativo (a ferramenta precisa ser scriptável desde o primeiro uso).

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-1** | Não existe wizard nem prompt interativo. `bkinc init --dest D` cria a estrutura no destino (`data/`, `.bkinc/catalog.db`, `.bkinc/lock`) e imprime o próximo comando; `bkinc backup` que encontra destino sem catálogo **inicializa automaticamente** e avisa numa linha de log. | Ferramenta de backup é usada em script/cron: qualquer pergunta travando o processo é um defeito. Auto-init remove um passo obrigatório sem perder o `init` explícito para quem quer preparar o HD antes. |
| **ADR-2** | Estado vazio é um caso de sucesso, não de erro: `status` num destino recém-inicializado imprime "nenhum snapshot" e sai com código 0. | Script que checa `bkinc status` logo após `init` não deve quebrar por "ausência de dados" — ausência de dados é informação, não falha. |

### 2.2 Setup Inicial

Scaffolding e ferramental.

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-3** | Python **3.11+** (uso de `tomllib`, `datetime.UTC`, melhorias de `pathlib`/`os`). | 3.11 é estável, amplamente disponível e evita compat shims; o teto de compatibilidade não compensa código defensivo num projeto novo. |
| **ADR-4** | **Zero dependências de runtime** — só biblioteca padrão (`argparse`, `sqlite3`, `hashlib`, `shutil`, `os`, `pathlib`, `json`). Dependências de desenvolvimento (pytest, ruff) são permitidas. | Um backup precisa rodar onde as coisas deram errado: pendrive de resgate, servidor sem internet, HD recém-formatado. Cada dependência é um jeito novo de o backup não rodar. Renuncia-se a `Typer`/`Rich` em troca de instalação trivial e binário PyInstaller pequeno. |
| **ADR-5** | Layout `src/` com `pyproject.toml` (PEP 621) e empacotamento `hatchling`; console script `bkinc`. | Padrão moderno; `src/` impede import acidental do pacote sem instalar e força o teste a exercitar o artefato empacotado. |
| **ADR-6** | Lint/formatação com **ruff** (config única em `pyproject.toml`), tipagem estática com `mypy --strict` no pacote `core/`. | ruff substitui flake8+isort+black com uma ferramenta só (menos fricção); `mypy` no núcleo pega erro de contrato antes do teste, e no núcleo o custo é baixo. |
| **ADR-7** | Distribuição primária por **`pipx install bkinc`**; binário standalone (PyInstaller, one-file) como artefato **opcional** de release. | `pipx` dá o comando global sem poluir interpretador; o binário só é prometido se alguém precisar de máquina sem Python — por isso é opcional e não bloqueia a v1. |
| **ADR-8** | Configuração persistente em `<destino>/.bkinc/config.toml` (TOML lido com `tomllib`); flags de CLI **sobrepõem** o arquivo. Sem configuração global no home do usuário. | O destino é o HD externo, que já é o contexto do backup: levar a config junto com os dados evita "funcionou na minha máquina". Um único local de config é mais auditável que dois. |

### 2.3 Componentes

Divisão em blocos funcionais (detalhe de classe é a Seção 8).

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-9** | Arquitetura **ports & adapters**: um núcleo (`core/`) puro — scanner, planner de delta, engine de cópia, políticas — que só conhece **Protocolos** (`ports.py`: `FileSystem`, `Catalog`, `Lock`, `Clock`, `Reporter`), e adaptadores concretos (`adapters/`) que falam com disco e SQLite. O núcleo **não importa** `sqlite3`, `argparse` nem `os` direto para I/O. | É o que torna o planner e o engine testáveis sem tocar em disco real (e sem HD externo plugado) e o que permite trocar "sistema de arquivos local" por "fake em memória" nos testes. DIP explícito, não por estética. |
| **ADR-10** | Concorrência = **um escritor por destino**, garantido por lock de arquivo (`<destino>/.bkinc/lock`) com PID + hostname + timestamp; lock órfão (PID morto) é detectado e assumido com aviso. | Backup paralelo no mesmo destino corrompe o catálogo e mistura deltas. Lock barato e explícito é preferível a "espero que ninguém rode junto". Não se constrói fan-out de threads: o gargalo é o disco, não a CPU. |

### 2.4 Frontend

**Não se aplica, porque `bkinc` é uma CLI sem telas.** Não há framework de UI,
gerenciamento de estado de interface nem roteamento. A superfície de interação
(texto de `--help`, formato da saída, tabela de códigos de saída, barra de
progresso) é **UX de terminal** e está descrita inline na [Seção 6](#6-design-e-ux);
conforme a skill, não existe plano `-design-ux.md` separado para CLI.

### 2.5 Backend

"Não há servidor" — o que se decide aqui é o motor de execução local e a
persistência.

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-11** | Catálogo em **SQLite** (`<destino>/.bkinc/catalog.db`), não JSON. Tabelas com `schema_version` em `meta`; escrita em transação; modo WAL desligado em favor de `journal_mode=DELETE` + commit único ao final da execução. | Índice de milhões de arquivos precisa de lookup por chave sem carregar tudo em memória — JSON exigiria reescrever o arquivo inteiro a cada run e é frágil a interrupção no meio. SQLite é stdlib, transacional e deixa o delta ser computado por query. |
| **ADR-12** | **Layout espelhado** no destino: `<destino>/data/<source_id>/<caminho relativo>`. Deduplicação por **hardlink** apenas como opt-in (`--dedupe`), dentro da mesma origem. Sem content-addressed store por chunks. | O usuário precisa abrir o HD e achar os arquivos mesmo sem a ferramenta (o backup não pode depender do catálogo para ser lido). Store por hash torna isso impossível; CDC é complexidade grande para ganho marginal em backup de arquivos de usuário. |
| **ADR-13** | Detecção de mudança **primária = tamanho + mtime** (ns); hash de conteúdo (`blake2b`) só quando `--verify-hash` ou quando mtime é "suspeito" (mtime igual, tamanho igual, mas arquivo já teve hash registrado e opção pedida). | Hash de tudo a cada run é o que torna o backup lento; mtime+tamanho erra raramente e o `--verify-hash` cobre quem não confia. `blake2b` (stdlib) é mais rápido que SHA-256 e suficiente para integridade, já que não é uso criptográfico contra adversário. |
| **ADR-14** | **Deleção é opt-in**: por padrão o destino só cresce; `--delete` espelha remoções da origem (arquivos somem do `data/` e viram `state='deleted'` no catálogo). Nunca há `--delete` "ligado" por config. | A falha mais cara de um backup é apagar o backup. O default tem que ser conservador; espelhar é escolha explícita do usuário, não efeito colateral. |
| **ADR-15** | Escrita **atômica**: copiar para `<arquivo>.bkinc-tmp-<runid>` na mesma pasta, `fsync`, e `os.replace` para o nome final. O catálogo só é **comitado** (`runs.status='ok'`) depois que todos os arquivos do run assentaram. | Queda de energia no meio da cópia não pode deixar um arquivo meio-escrito no lugar do arquivo bom, nem um catálogo dizendo que um arquivo existe quando ele não existe. |
| **ADR-16** | **Nenhum provedor externo / nenhuma IA** é integrado. Não há camada de isolamento de SDK porque não há SDK. | Requisito explícito do usuário ("nada de IA"). Registrar a decisão evita que alguém "melhore" a ferramenta com um classificador depois. |

### 2.6 API *(se necessário)*

**Não se aplica, porque `bkinc` não expõe API de rede.** Não há REST/GraphQL/RPC
nem contrato HTTP, portanto não se decide versionamento de URL, autenticação de
cliente ou paginação de endpoints. O único "contrato" da ferramenta é o
**contrato de linha de comando** (Seção 6) e as **interfaces internas em Python**
(Seção 8), que são versionadas com o próprio pacote. A compatibilidade entre
máquinas fica a cargo do **schema do catálogo** (ver `<slug>-data-model.md`,
seção de Migrations), não de um esquema de API.

### 2.7 Configurações de PWA

**Não se aplica, porque `bkinc` não é uma aplicação web.** Não há manifest,
service worker, cache offline nem instalabilidade — não existe navegador no
fluxo. O objetivo "funciona offline" já é satisfeito *por natureza* (a
ferramenta é local e não usa rede), o que é diferente de um PWA habilitado para
offline.

### 2.8 Testes

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-17** | **pytest** com três camadas: `unit/` (núcleo com `FileSystem` fake em memória — sem disco), `integration/` (adaptadores reais contra `tmp_path`, SQLite real e FS real) e `e2e/` (o comando executado via `subprocess` num par origem/destino em `tmp_path`, cobrindo exit codes, `--json` e lock). | O núcleo só é testável barato se o fake existir (ADR-9); por isso a camada unit não toca disco. e2e precisa exercitar o processo de verdade — exit code e JSON são contrato do usuário e só valem se medidos no binário. |
| **ADR-18** | Cobertura mínima **85%** em `core/` (branch coverage) e **100% dos caminhos de erro mapeados a exit code**; nenhuma meta de cobertura global. | Cobertura global premia teste de getter; o valor está no núcleo (decisão de delta) e na tabela de exit codes (contrato). Cobertura em CLI/adaptador trivial não paga o custo. |
| **ADR-19** | Todo **Caso de Borda da Seção 5 vira pelo menos um caso de teste** e todo método de contrato não-trivial do `-code-model.md` idem. Testes de FS real usam `tmp_path` e nunca um caminho fixo do sistema. | Sem essa amarra, casos de borda ficam decorativos na spec. Detalhe em `<slug>-test-plan.md`. |

---

## 3. Requisitos Funcionais

Convenção: **(pedido)** = veio do usuário; **(inferido)** = baseline de CLI de
`references/rf-nfr-baseline.md` + padrão de mercado de ferramentas de backup,
adaptado. Feedback para edição/remoção antes de implementar.

| ID | Requisito | Critério de aceite |
|---|---|---|
| **RF-01** | Fazer backup de uma ou mais pastas locais para uma unidade de destino (HD externo). **(pedido)** | `bkinc backup SRC1 SRC2 --dest D` copia os arquivos das duas origens; `D/data/` contém uma pasta por origem; saída final lista as origens processadas. |
| **RF-02** | O backup é **incremental**: na segunda execução, arquivos inalterados não são recopiados. **(pedido)** | Rodar `backup` duas vezes sem mudar a origem: a 2ª run reporta `copied=0` e sai em 0; tempo da 2ª run < 25% da 1ª para uma origem de ≥ 2 GB. |
| **RF-03** | Aceitar múltiplas origens numa única execução, mantendo cada origem isolada no destino. **(inferido)** | Duas origens com arquivo de mesmo nome relativo (`a/x.txt`, e `b/x.txt` com conteúdo diferente) resultam em dois arquivos distintos no destino, ambos íntegros. |
| **RF-04** | Excluir arquivos/pastas por padrão glob repetível. **(inferido)** | `--exclude '*.iso' --exclude '*/node_modules/*'` faz `status`/relatório final não listarem nenhum caminho correspondente como copiado; exclusão vale para subárvores. |
| **RF-05** | Modo `--dry-run` que calcula o plano sem escrever nada no destino. | `--dry-run` numa origem nova reporta `to_copy=N, bytes=M` e **não cria** arquivo nenhum em `data/`; catálogo e mtime do destino inalterados (verificável por comparação de snapshot de diretório). |
| **RF-06** | Detectar mudança por tamanho + mtime; `--verify-hash` força comparação por hash `blake2b`. **(inferido)** | Alterar conteúdo sem mudar tamanho e sem mudar mtime → sem `--verify-hash` é pulado; com `--verify-hash` é recopiado. |
| **RF-07** | Política de remoção: por padrão **preservar** o que sumiu da origem; `--delete` espelha (remove do destino). **(inferido)** | Arquivo apagado na origem: sem `--delete`, continua no destino e vira `deleted` só no catálogo; com `--delete`, some de `data/` e o relatório conta `deleted=1`. |
| **RF-08** | Retomar após interrupção: um run interrompido não corrompe o destino e a próxima run completa o que falta. **(inferido)** | Interromper com Ctrl+C no meio e rodar de novo: nenhum arquivo `.bkinc-tmp-*` fica visível, catálogo não registra o run abortado como `ok`, e a run seguinte copia exatamente os arquivos restantes. |
| **RF-09** | `restore`: trazer arquivos do destino de volta para uma pasta local. **(inferido)** | `bkinc restore --dest D --into R` recria a árvore em `R` com tamanho e mtime iguais aos originais; `--path GLOB` restaura subconjunto. |
| **RF-10** | `status`: mostrar o que o catálogo do destino sabe (origens, último snapshot, contagem de arquivos/bytes, estado). **(inferido)** | `bkinc status --dest D` em destino com 1 snapshot imprime origem, timestamp do último run e total de arquivos; em destino vazio imprime "nenhum snapshot" e sai 0. |
| **RF-11** | `verify`: conferir integridade dos arquivos no destino contra o catálogo. **(inferido)** | Após alterar um byte de um arquivo em `data/`, `bkinc verify` aponta o caminho divergente e sai com código de falha de verificação; sem alteração, sai 0. |
| **RF-12** | `--help` completo, para o comando raiz e para cada subcomando, com exemplo de uso. **(inferido)** | `bkinc --help`, `bkinc backup --help`, `bkinc restore --help` … cada um sai 0 e exibe pelo menos um bloco de exemplo com `bkinc` na primeira linha. |
| **RF-13** | Códigos de saída distintos por classe de erro (não só 0/1). **(inferido)** | Cada linha da tabela de exit codes da Seção 6 é reproduzível por um teste e2e que provoca aquele erro. |
| **RF-14** | Modo não-interativo: todas as decisões são cobertas por flags; nada lê de `stdin`. **(inferido)** | Executar qualquer subcomando com `stdin` fechado (`< /dev/null` / `NUL`) nunca trava e sempre termina com um exit code conhecido. |
| **RF-15** | Saída máquina-legível: `--json` (relatório estruturado) e `--quiet` (silêncio exceto erro). **(inferido)** | `bkinc backup … --json` emite **um** objeto JSON válido em stdout, parseável por `json.loads`, com `status` e contadores; `--quiet` não emite nada em stdout quando o run tem sucesso. |
| **RF-16** | Registrar cada execução num log de execuções consultável (`status --runs`). **(inferido)** | Após 3 runs, `bkinc status --runs --dest D` lista 3 entradas com timestamp, duração e contadores de cada uma. |
| **RF-17** | Normalizar caminhos de origem (canônico, absoluto, sem `..`, sem depender de trailing slash) e atribuir um `source_id` estável. **(inferido)** | `./Fotos/`, `Fotos`, `C:\Users\X\Fotos` e `C:/Users/X/Fotos` (mesmo diretório) resolvem para o **mesmo** `source_id` e não criam duplicata no destino. |
| **RF-18** | Preservar mtime (e permissões quando o FS destino permitir) ao copiar. **(inferido)** | Após backup, mtime do arquivo no destino bate com o da origem com precisão de 1 s; em destino POSIX, modo também é preservado. |
| **RF-19** | Validar a combinação origem/destino antes de copiar e recusar configurações destrutivas. **(inferido)** | `--dest` dentro de uma origem, `--dest` igual a uma origem, origem sendo raiz de volume, ou destino sem permissão de escrita → sai com o código correspondente e **zero** escrita em `data/`. |
| **RF-20** | Impedir execução concorrente no mesmo destino. **(inferido)** | Dois `bkinc backup` simultâneos no mesmo destino: o segundo sai com código de lock ativo e mensagem clara; lock órfão (PID morto) é retomado com aviso. |
| **RF-21** | Avisar (sem abortar) quando o destino tem espaço insuficiente para o delta esperado. **(inferido)** | Delta estimado > espaço livre → mensagem `espaço insuficiente` e código específico **antes** de copiar o 1º byte. |

---

## 4. Requisitos Não Funcionais

Todas as linhas são **(inferido)** do baseline de CLI + domínio de backup, exceto
quando marcado. "Critério de aceite" é mensurável; nada de "funciona bem".

| NFR | Descrição | Critério de aceite |
|---|---|---|
| **Nomenclatura** | Código (módulos, classes, funções, variáveis) em **inglês**, PEP 8; mensagens ao usuário **em português (pt-BR)**; `ruff` sem erro e `mypy --strict` limpo em `core/`. | `ruff check` e `mypy --strict src/bkinc/core` retornam 0; nenhum identificador em português no pacote. |
| **Acoplamento** | Núcleo depende só de Protocolos (`ports.py`); `bkinc.core.*` **não importa** `argparse`, `sqlite3` nem `bkinc.adapters.*` nem `bkinc.cli.*`. | Teste de arquitetura que varre imports de `core/` falha se aparecer qualquer um desses imports (regra verificável por inspeção, Seção 7). |
| **Privacidade** | Zero rede e zero telemetria: nenhum socket é aberto; nenhum dado sai da máquina. | `grep` por `socket`/`urllib`/`requests`/`http` em `src/` retorna vazio; teste e2e roda com rede indisponível e passa. |
| **Concorrência** | Um escritor por destino via lock de arquivo; leitores (`status`, `verify`) podem rodar sem lock. | Segundo escritor simultâneo recebe código de lock; `status` durante um backup ativo retorna em < 1 s sem bloquear. |
| **Resiliência** | Falha em um arquivo individual **não aborta** o run: o arquivo é marcado `failed` e a execução termina com código de falha parcial. Erro fatal (origem ausente, catálogo inválido) aborta antes de escrever. | De um lote de 100 arquivos com 1 sem permissão de leitura, o run copia 99, reporta `failed=1` e sai com código 5. |
| **Segurança** | Nunca escrever fora de `<destino>/data/`; caminho relativo de entrada é validado contra traversal (`..`); **symlinks não são seguidos** por padrão (registrados como link). | Origem contendo symlink para fora da árvore não faz o destino conter o alvo; nenhum arquivo é criado fora de `<destino>/data/` (verificado por varredura do destino). |
| **Performance** | Streaming com buffer (nunca ler arquivo inteiro em memória); memória do núcleo **independente do número de arquivos**; throughput ≥ 60% do `robocopy`/`cp` local no mesmo disco. | Backup de origem com 200k arquivos pequenos usa RSS < 250 MB; cópia de um arquivo de 10 GB usa RSS < 100 MB. |
| **Idempotência** | Rodar o mesmo comando duas vezes com a mesma entrada não corrompe estado nem dispara cópia redundante. | A 2ª execução idêntica reporta `copied=0, failed=0` e deixa o catálogo com o mesmo número de arquivos. |
| **Portabilidade** | SO alvo explícitos: Windows, macOS, Linux. Caminhos longos do Windows (> 260) tratados; comparação de caminho **case-insensitive no Windows, sensitive no Linux**. | Suite unit roda verde nos 3 SOs em CI; origem Windows com caminho de 300 chars é copiada sem erro. |
| **Dados locais** | Única estado persistente = `<destino>/.bkinc/` (catálogo, lock, config, log). Nada é gravado no home do usuário nem em `%APPDATA%`. | Rodar a ferramenta não cria nem altera arquivo fora de `<destino>/.bkinc/` e dos arquivos de backup. |
| **Recuperabilidade** | Catálogo é reconstruível: `bkinc init --rebuild` reindexa o destino varrendo `data/` se o `catalog.db` for perdido. | Apagar `catalog.db` e rodar `init --rebuild` restaura a contagem de arquivos por origem a partir do próprio `data/`. |
| **Observabilidade** | Progresso em `stderr` (nunca em `stdout`, que é reservado a dado), resumo final, `--verbose` com detalhe por arquivo, `--json` para máquina. | Redirecionando `stdout` para arquivo com `--json`, o arquivo é JSON válido e a barra de progresso aparece só no terminal. |
| **Instalação** | `pipx install bkinc` (ou `pip install`) cria o comando `bkinc`; **zero** dependências de runtime. | Em ambiente virtual limpo, `pip install .` instala sem baixar pacote de terceiros e `bkinc --version` funciona offline. |
| **Compatibilidade de dados** | `catalog.db` carrega `schema_version`; versão de ferramenta mais nova que o schema exige migração explícita, nunca migração silenciosa. | Abrir catálogo de schema futuro sem migração → código 9 com mensagem de versão; nenhuma escrita feita. |
| **Manutenibilidade** | Funções de núcleo ≤ ~40 linhas, sem números mágicos (constantes nomeadas), docstrings em API pública. | `ruff` (complexidade) sem erro e revisão aponta ≤ 1 função acima de 40 linhas por módulo de núcleo. |

---

## 5. Regras de Negócio e Casos de Borda

### Regras de Negócio

Tudo **(inferido)** do domínio, salvo marcação. Toda regra tem critério de aceite.

| Regra | Descrição | Critério de aceite |
|---|---|---|
| **RN-01** | O destino só é escrito dentro de `<destino>/data/` e `<destino>/.bkinc/`. | Nenhum caminho resolvido de escrita começa fora dessas duas raízes (checado no código e por varredura em teste e2e). |
| **RN-02** | Mudança é detectada por tamanho + mtime (ns). Só `--verify-hash` (ou mtime igual com tamanho igual e hash anterior divergente, quando a opção está ligada) força reavaliação por hash. | Arquivo com mesmo tamanho/mtime e conteúdo diferente **não** é recopiado por padrão. |
| **RN-03** | Toda cópia é atômica: temporário no mesmo diretório do destino + `os.replace`; temporários órfãos de run anterior são varridos no início do run. | Nunca existe arquivo final parcial: matar o processo no meio não deixa o nome final com bytes incompletos. |
| **RN-04** | `<destino>/.bkinc/` é reservado e nunca é origem nem alvo de cópia; se estiver dentro de uma origem, é excluído automaticamente. | Origem == destino (após canonicalização) é recusada; origem contendo `.bkinc/` não copia `.bkinc/`. |
| **RN-05** | Arquivo inalterado nunca é recopiado (base da incrementalidade). | 2ª run idêntica: `copied=0`. |
| **RN-06** | Deleção é **opt-in** (`--delete`); default preserva o destino. | Sem a flag, arquivo removido da origem permanece byte a byte igual no destino. |
| **RN-07** | Um `run` só é comitado (`status='ok'`) se terminou sem erro fatal; erro parcial grava `status='partial'`; interrupção grava `status='interrupted'`. | Após Ctrl+C, `status --runs` mostra `interrupted`, nunca `ok`. |
| **RN-08** | Uma origem é identificada por `source_id = blake2b(caminho canônico + hostname)[0:16]`, estável entre execuções no mesmo host. | Reexecutar com caminho equivalente (Seção RF-17) reusa o mesmo `source_id` e a mesma pasta `data/<source_id>/`. |
| **RN-09** | Origens distintas nunca colidem no destino: cada uma tem sua subpasta por `source_id`. | Duas origens com árvores homônimas produzem `data/<idA>/` e `data/<idB>/` sem sobrescrita. |
| **RN-10** | mtime é preservado no destino; a comparação futura usa o mtime **da origem**, não o do destino. | Após backup, `mtime(destino) == mtime(origem)` e a run seguinte considera o arquivo inalterado. |
| **RN-11** | Symlinks não são seguidos por padrão; são registrados como entradas `kind='symlink'` com o alvo em texto. `--follow-symlinks` opta por segui-los, com detecção de ciclo. | Origem com link para fora não traz o conteúdo do alvo; `--follow-symlinks` com ciclo termina com erro claro em vez de loop infinito. |
| **RN-12** | Espaço livre é pré-verificado contra a soma dos bytes do delta; margem de segurança de 5% é exigida. | Delta que caberia "no limite" mas viola a margem aborta com código de espaço insuficiente antes de copiar. |
| **RN-13** | O catálogo é a fonte de verdade **do índice**, mas os arquivos em `data/` são a fonte de verdade **dos dados**: perder o catálogo custa uma reindexação, nunca os dados. | `init --rebuild` reconstrói índices a partir de `data/` sem tocar nos arquivos. |

### Casos de Borda

| Cenário | Comportamento esperado |
|---|---|
| Origem não existe / não é acessível | Aborta antes de qualquer escrita, código **3**, mensagem nomeando o caminho. |
| Destino não montado (HD desconectado) ou raiz inexistente | Aborta, código **4**; mensagem sugere verificar o cabo/letra da unidade. |
| Destino somente leitura / sem permissão de escrita | Aborta, código **4**, sem criar `.bkinc/`. |
| `--dest` dentro de uma origem, ou igual a uma origem | Recusa, código **2**, explicando o risco de recursão; nenhuma escrita. |
| Origem é a raiz de um volume (`C:\` ou `/`) | Recusa por padrão, código **2**; exige `--allow-root-source` para prosseguir. |
| `.bkinc/` presente dentro de uma origem | Excluído automaticamente do scan (RN-04); não aparece no relatório nem em `--json`. |
| Caminho de arquivo > 260 chars no Windows | Usa prefixo `\\?\` para leitura e escrita; arquivo é copiado normalmente; nenhum erro `PATH_TOO_LONG`. |
| Caminho com caracteres não representáveis em UTF-8 no Windows (surrogates) | Caminho é registrado com `surrogateescape`; a cópia não perde o arquivo nem corrompe o catálogo. |
| Arquivo muda de tamanho entre o scan e a cópia (sendo escrito) | Engine re-checa (size/mtime) imediatamente antes de copiar; se mudou, marca `skipped_changing` e tenta no próximo run; não aborta o run. |
| Arquivo desaparece entre scan e cópia (race) | Tratado como `deleted` naquele run; contadores refletem `deleted+=1`; run continua. |
| Arquivo em uso com lock exclusivo (Windows sharing violation) | Retry com backoff (3 tentativas, ~0.5/1/2 s); persistindo, marca `failed` e segue; run termina com código **5**. |
| Disco de destino enche durante a cópia (apesar do precheck) | Aborta o run corrente, remove o temporário em curso, grava `status='partial'`, código **8**; catálogo não comita os arquivos não confirmados. |
| Arquivo > 4 GB e destino em FAT32/exFAT com limite de tamanho | Detecta limite do FS destino antes de copiar; marca `failed` com motivo `destino_não_suporta_tamanho`, código **5**, sem tentar 4 GB para só então falhar. |
| Duas origens com mesmo caminho relativo e mesmo nome | Não colidem: `source_id` separa (RN-09). |
| Duas origens com nomes que diferem só no case, destino case-insensitive | Detecta colisão de case dentro da **mesma** origem (impossível no Windows, possível entre origens) e separa por `source_id`; na mesma origem, registra aviso e mantém a primeira. |
| Interrupção por Ctrl+C (SIGINT) | Encerra como `interrupted` (não `ok`), remove temporários do run, libera o lock, código **130**; próxima run retoma. |
| `SIGKILL` / queda de energia no meio do run | Lock fica órfão; próxima run detecta PID morto, assume o lock com aviso e varre temporários `*.bkinc-tmp-*`. |
| Lock ativo por processo vivo | Recusa, código **6**, mensagem com PID e hostname do detentor. |
| `catalog.db` ausente mas `data/` populado | Aviso "catálogo ausente; rode `init --rebuild`"; `backup` oferece reconstrução implícita com confirmação por flag `--rebuild-index`; sem a flag, aborta com código **9**. |
| `catalog.db` corrompido (`malformed`) | Aborta com código **9**, preserva o arquivo como `catalog.db.corrupt-<ts>` e instrui `init --rebuild`; **não** apaga dados. |
| `schema_version` do catálogo mais novo que a ferramenta | Aborta com código **9**, mensagem "atualize o bkinc"; nenhuma escrita. |
| Zero arquivos na origem (vazia) | Sucesso, `copied=0`, snapshot vazio com código **0**; não é erro. |
| `--exclude` que exclui **tudo** | Sucesso com `copied=0` e **aviso** de que todos os arquivos foram excluídos (provável padrão errado); código **0**. |
| mtime no futuro ou anterior a 1970 (relógio errado / arquivo de sistema) | mtime é registrado como está, sem clamp; não dispara recópia infinita; aviso em `--verbose`. |
| Permissão negada de leitura em arquivo individual | Marca `failed` com motivo `permission_denied`; run continua; código **5**. |
| Hardlink na origem | Copiado como arquivo regular (deslinkado); registrado `kind='file'` com `nlink>1` no log verbose. |
| Unidade de destino montada em dois pontos (mesmo dispositivo por dois caminhos) | Ambos resolvem para o mesmo `catalog.db`; o lock impede run simultâneo; origem/destino canônicos evitam cópia dupla. |
| Origem contém um socket/named pipe/device file | Pulado com `kind='special'` (não copiável); não é `failed`; registrado em `--verbose`. |
| Hash do arquivo recém-copiado diverge do hash da origem (com `--verify-hash`) | Retry uma vez; persistindo, marca `failed`, código **7**, mantém o arquivo suspeito mas **não** o registra como `ok` no catálogo. |
| `--json` combinado com `--quiet` | Conflito de flags: código **2** com mensagem explícita (JSON já é saída máquina; quiet é silêncio). |
| `--delete` numa origem recém-adicionada (destino ainda não tinha essa origem) | Não deleta nada: o delta de remoção só existe quando há snapshot anterior da **mesma** origem. |

---

## 6. Design e UX

`bkinc` é CLI: **não há telas**, logo não existe plano separado
`<slug>-design-ux.md` (a skill só o exige quando há interface visual a
construir). A UX inteira é de terminal e está descrita aqui, inline.

O tom é **operacional e sóbrio**: a ferramenta fala em português, numa linha por
evento, e nunca esconde o que fez. Nada de emoji decorativo nem banners ASCII.
Reset de cores, marca de sucesso e de aviso vêm de uma paleta mínima (verde/amarelo/vermelho)
que é **desligada automaticamente** quando a saída não é um TTY ou quando
`NO_COLOR` está definido; logo, `bkinc` é seguro para pipe e log.

### Superfície de comandos

```
bkinc [--version] [--help] <comando> [opções]

Comandos:
  init      Prepara (ou reinicializa) a estrutura no destino.
  backup    Copia o delta das origens para o destino. Comando principal.
  status    Mostra o que o catálogo do destino sabe (snapshots e runs).
  verify    Confere a integridade dos arquivos do destino contra o catálogo.
  restore   Traz arquivos do destino de volta para uma pasta local.

Opções globais:
  --dest PATH        Unidade/pasta de destino (HD externo). Obrigatório exceto em --version/--help.
  --json             Relatório em JSON em stdout (sobrepõe a saída humana).
  --quiet            Silencia stdout em caso de sucesso (stderr de erro permanece).
  --verbose          Detalhe por arquivo (copiado/pulado/falho).
  --no-color         Desliga cor (também automático fora de TTY; honra NO_COLOR).
  --no-progress      Desliga a barra de progresso (também automático fora de TTY).
```

### Exemplos no `--help` (RF-12)

Todo subcomando traz um bloco `Exemplos:` no `epilog` do `argparse`, com pelo
menos uma linha executável, por exemplo em `bkinc backup --help`:

```bash
# Backup incremental de duas pastas para o HD externo (E: no Windows, /mnt/hd no Linux)
bkinc backup "C:\Users\HIGO\Fotos" "C:\Users\HIGO\Docs" --dest E:\Backup

# Simular sem escrever nada, ignorando ISOs e node_modules
bkinc backup ./projetos --dest /mnt/hd --dry-run --exclude '*.iso' --exclude '*/node_modules/*'

# Espelhar remoções e forçar verificação por hash, em modo script
bkinc backup ./projetos --dest /mnt/hd --delete --verify-hash --json --quiet
```

### Formato da saída humana

Cada evento é uma linha curta em `stderr`; o **resumo final** vai para `stdout`
(exceto com `--quiet`):

```text
bkinc backup  run 2026-05-12T14:03:11  source C:\Users\HIGO\Fotos
  destino: E:\Backup  (livre: 412,8 GB)
  scan: 12.480 arquivos, 38,2 GB
  copiados: 183 (1,4 GB)   pulados: 12.297   removidos: 0   falhos: 0
  snapshot: 12.480 arquivos, 38,2 GB   em 00:01:47
```

Barra de progresso (só em TTY, em `stderr`): linha única reescrita com
`arquivos 183/480  bytes 1,4 GB/3,9 GB  ETA 00:02:10`, atualizada a cada
~200 ms (throttle evita travar a cópia em HD lento).

### Relatório `--json` (RF-15)

Um único objeto JSON em `stdout` ao final (nada de JSON por linha):

```json
{
  "tool": "bkinc",
  "version": "1.0.0",
  "run_id": "4f1c9a7b2e0d4a8f",
  "status": "ok",
  "exit_code": 0,
  "sources": [
    {
      "source_id": "a1b2c3d4e5f60718",
      "path": "C:\\Users\\HIGO\\Fotos",
      "scanned": 12480,
      "copied": 183,
      "skipped": 12297,
      "deleted": 0,
      "failed": 0,
      "bytes_copied": 1450000000
    }
  ],
  "destination": { "path": "E:\\Backup", "free_bytes": 443200000000 },
  "duration_ms": 107000
}
```

Em erro fatal, o mesmo envelope volta com `"status": "error"`, `"exit_code"`
não-zero e `"error": { "code": 4, "message": "..." }` — sempre parseável por
`json.loads`, inclusive em falha.

### Tabela de códigos de saída (RF-13)

| Código | Classe | Exemplo |
|---|---|---|
| **0** | Sucesso (inclusive "nada a fazer" e origem vazia) | 2ª run idêntica: `copied=0` |
| **1** | Erro interno inesperado (bug) | traceback capturado |
| **2** | Erro de uso / argumentos inválidos | `--json` com `--quiet`; destino dentro da origem |
| **3** | Origem inexistente ou inacessível | `backup ./nao-existe` |
| **4** | Destino indisponível, não montado, ou sem escrita | HD desconectado |
| **5** | Falha parcial (≥ 1 arquivo não copiado) | arquivo em uso / permissão negada |
| **6** | Lock ativo (outra execução no destino) | 2 backups simultâneos |
| **7** | Falha de verificação (hash divergente) | `verify` ou `--verify-hash` |
| **8** | Espaço insuficiente no destino | HD quase cheio |
| **9** | Catálogo inválido/corrompido ou schema incompatível | `catalog.db` corrompido |
| **130** | Interrompido por SIGINT (Ctrl+C) | usuário cancelou |

`--quiet` não altera o código de saída; `--json` **sempre** emite o envelope,
mesmo em erro, para o script poder ler `exit_code` do corpo.

### Princípios de UX que viram requisito

1. **stdout é dado, stderr é conversa.** Progresso e mensagens humanas em
   `stderr`; só o resumo/JSON em `stdout` (NFR Observabilidade).
2. **Nunca perguntar.** Nada lê de `stdin` (RF-14); ausência de decisão vira
   default conservador, não prompt.
3. **Falha é explícita e classificada.** Cada erro mapeia para um código e uma
   mensagem que diz *o que fazer* ("verifique se o HD está conectado"), não só
   *o que aconteceu*.
4. **Default seguro.** Sem `--delete`, o destino nunca perde arquivo (RN-06).

---

## 7. Arquitetura

Visão de alto nível (pastas/módulos, não arquivo por arquivo). A árvore
detalhada e final é responsabilidade única de `<slug>-code-model.md` — não
duplicada aqui.

```text
bkinc/
├── src/bkinc/
│   ├── cli/         # parsing argparse, mapeamento de flags→casos de uso, renderização
│   ├── core/        # núcleo puro: scanner, planner de delta, engine, políticas, modelos
│   ├── adapters/    # implementações concretas: FS local, SQLite, lock de arquivo, reporters
│   └── ports.py     # Protocolos que o núcleo consome (FileSystem, Catalog, Lock, Clock, Reporter)
├── tests/           # unit/ (fake FS) · integration/ (tmp_path + sqlite) · e2e/ (subprocess)
└── pyproject.toml   # PEP 621, ruff, mypy, console script `bkinc`
```

Árvore de arquivos detalhada: ver `<slug>-code-model.md`.

| Parte | Depende de | Não deve depender de |
|---|---|---|
| `bkinc.cli` | `bkinc.core`, `bkinc.ports`, `bkinc.adapters` | `sqlite3` direto; lógica de decisão de delta (isso é `core`) |
| `bkinc.core` | `bkinc.ports` (só Protocolos) e stdlib pura (`pathlib`, `hashlib`, `dataclasses`) | `bkinc.cli`, `bkinc.adapters`, `sqlite3`, `argparse` |
| `bkinc.adapters` | `bkinc.ports`, stdlib (`os`, `sqlite3`, `shutil`) | `bkinc.cli`; regras de negócio (adaptador não decide política) |
| `bkinc.ports` | stdlib de tipagem (`typing`, `abc`) | qualquer outro módulo do projeto |
| `tests.unit` | `bkinc.core` + `bkinc.ports` (fake FS em memória) | disco real, `sqlite3` |
| `tests.integration` | `bkinc.adapters` | rede; caminho fixo do sistema (só `tmp_path`) |
| `tests.e2e` | process `bkinc` via `subprocess` | imports internos do pacote |

Fluxo de uma execução (governança, não execução): `cli` valida flags e monta os
adaptadores → `core.engine` pede ao `FileSystem` o scan da origem → `planner`
consulta o `Catalog` (via Protocolo) e produz o `ChangeSet` → `engine` copia o
delta usando `FileSystem` (escrita atômica) → `Catalog.commit(run)` grava o
resultado → `Reporter` emite o resumo. O núcleo nunca sabe que por baixo existe
SQLite ou `os.replace`.

---

## 8. Modelagem de Código

Paradigma **OOP enxuto sobre um núcleo funcional**: o domínio é expresso em
`dataclasses` imutáveis (`FileEntry`, `ChangeSet`, `RunResult`) e as operações
são funções/métodos puros quando possível; classes concretas existem só nas
fronteiras (adaptadores). Tipagem **estática obrigatória** em `core/`
(`mypy --strict`), satisfazendo PEP 8 e SOLID — em especial **DIP** (o núcleo
depende de `Protocolos`, não de `os`/`sqlite3`) e **ISP** (cinco Protocolos
pequenos em vez de uma "GodInterface" de backup). Interfaces só existem onde há
variação real: o sistema de arquivos, o catálogo, o lock, o relógio e o
reporter — não se cria Protocol para tudo.

Plano detalhado e autoexecutável: `<slug>-code-model.md`.

---

## 9. Modelagem de Dados

Persistência própria **sim, e é o coração da incrementalidade**: um catálogo
**SQLite** em `<destino>/.bkinc/catalog.db`, normalizado o suficiente para
responder "o que mudou desde o último run?" por query indexada, sem carregar o
índice inteiro em memória. O schema guarda metadados (`meta`), origens
(`sources`), execuções (`runs`), o estado atual de cada arquivo por origem
(`files`, chave `(source_id, rel_path)`) e o *log* de mudanças por run
(`changes`). Os **dados** vivem em `<destino>/data/<source_id>/...` em layout
espelhado — o catálogo indexa, mas não é a única cópia da informação.

Plano detalhado e autoexecutável: `<slug>-data-model.md`.

---

## 10. Estratégia de Entregas por Fases (Milestones)

Despachante: decide **quando** cada etapa dos planos separados entra. Marcos
sequenciais, cada um com entrega que o usuário consegue ver rodando. Onde há
plano separado, a referência aponta a etapa que fecha.

### Marco 1 — Esqueleto instalável e `--help` real

**O que o usuário vê:**
```bash
pipx install . && bkinc --version && bkinc backup --help
# → "bkinc 1.0.0"
# → help do subcomando backup com bloco "Exemplos:" contendo uma linha bkinc
```

**Comando de verificação:**
```bash
pytest tests/e2e/test_help_and_version.py -q
```

**Critério de aceite:**
- `bkinc --version` sai 0 e imprime `bkinc <semver>`.
- `bkinc --help`, `bkinc backup --help`, `bkinc restore --help` saem 0 com exemplos.
- Nenhuma dependência de runtime instalada (`pip show bkinc` sem `Requires`).

**Planos referenciados:** Etapa 1 de `<slug>-code-model.md`; casos T-01–T-03 de `<slug>-test-plan.md`.

**Arquivos criados:**
```text
pyproject.toml
src/bkinc/__init__.py
src/bkinc/__main__.py
src/bkinc/cli/app.py
src/bkinc/cli/exit_codes.py
tests/e2e/test_help_and_version.py
```

### Marco 2 — Catálogo e primeiro backup completo

**O que o usuário vê:**
```bash
bkinc init --dest E:\Backup
bkinc backup "C:\Users\HIGO\Fotos" --dest E:\Backup
# → resumo: "copiados: 12480 (38,2 GB)  falhos: 0"
bkinc status --dest E:\Backup
# → origem, último run, 12480 arquivos
```

**Comando de verificação:**
```bash
pytest tests/integration/test_first_backup.py tests/e2e/test_init_and_status.py -q
```

**Critério de aceite:**
- `data/<source_id>/` reproduz a árvore da origem byte a byte.
- `status` em destino recém-inicializado imprime "nenhum snapshot" e sai 0.
- Escrita é atômica: nenhum `*.bkinc-tmp-*` permanece após o run.

**Planos referenciados:** Etapa 1–2 de `<slug>-data-model.md` + Etapa 2–3 de `<slug>-code-model.md`; casos T-04–T-10 de `<slug>-test-plan.md`.

**Arquivos criados:**
```text
src/bkinc/ports.py
src/bkinc/core/models.py
src/bkinc/core/paths.py
src/bkinc/core/scanner.py
src/bkinc/core/errors.py
src/bkinc/adapters/local_fs.py
src/bkinc/adapters/sqlite_catalog.py
src/bkinc/cli/commands.py
```

### Marco 3 — Incremental de verdade

**O que o usuário vê:**
```bash
bkinc backup "C:\Users\HIGO\Fotos" --dest E:\Backup    # 2ª vez, sem mudanças
# → "copiados: 0  pulados: 12480  falhos: 0"   (bem mais rápido)
```

**Comando de verificação:**
```bash
pytest tests/unit/test_planner.py tests/integration/test_incremental.py -q
```

**Critério de aceite:**
- 2ª run idêntica: `copied=0`, exit 0.
- Alterar 1 arquivo (size/mtime): só ele é recopiado.
- Alterar conteúdo sem mexer em size/mtime: **não** recopia sem `--verify-hash`; recopia com a flag.

**Planos referenciados:** Etapa 2 de `<slug>-code-model.md`; casos T-11–T-16 de `<slug>-test-plan.md`.

**Arquivos criados:**
```text
src/bkinc/core/planner.py
src/bkinc/core/hashing.py
src/bkinc/core/policies.py
tests/unit/test_planner.py
```

### Marco 4 — Segurança operacional: lock, validação, códigos de saída

**O que o usuário vê:**
```bash
bkinc backup C:\Users\HIGO\Fotos --dest C:\Users\HIGO\Fotos
# → erro: destino dentro da origem (exit 2), nada escrito
bkinc backup ./x --dest /mnt/hd   # em paralelo, 2ª instância
# → erro: lock ativo, PID 4321@host (exit 6)
```

**Comando de verificação:**
```bash
pytest tests/e2e/test_exit_codes.py tests/integration/test_lock.py -q
```

**Critério de aceite:**
- Cada linha da tabela de exit codes da Seção 6 tem teste e2e que a reproduz.
- Origem==destino, destino dentro da origem e origem raiz são recusados sem escrita.
- Lock órfão (PID morto) é retomado com aviso; lock vivo recusa com código 6.

**Planos referenciados:** Etapa 4 de `<slug>-code-model.md` + Etapa 2 de `<slug>-data-model.md`; casos T-17–T-24 de `<slug>-test-plan.md`.

**Arquivos criados:**
```text
src/bkinc/adapters/file_lock.py
src/bkinc/core/validate.py
tests/e2e/test_exit_codes.py
tests/integration/test_lock.py
```

### Marco 5 — Auditoria e recuperação: `verify` e `restore`

**O que o usuário vê:**
```bash
bkinc verify --dest E:\Backup
# → "integridade OK: 12480 arquivos"
bkinc restore --dest E:\Backup --into D:\recuperado --path "*.jpg"
# → restaura subconjunto, preservando mtime
```

**Comando de verificação:**
```bash
pytest tests/integration/test_verify.py tests/integration/test_restore.py -q
```

**Critério de aceite:**
- Byte alterado em `data/`: `verify` aponta o caminho e sai 7.
- `restore` recria árvore com tamanho e mtime iguais; `--path` filtra.
- Apagar `catalog.db` e rodar `init --rebuild` reindexa a partir de `data/`.

**Planos referenciados:** Etapa 3 de `<slug>-data-model.md` + Etapa 5 de `<slug>-code-model.md`; casos T-25–T-30 de `<slug>-test-plan.md`.

**Arquivos criados:**
```text
src/bkinc/core/verifier.py
src/bkinc/core/restorer.py
tests/integration/test_verify.py
tests/integration/test_restore.py
```

### Marco 6 — Modo máquina e distribuição

**O que o usuário vê:**
```bash
bkinc backup ./projetos --dest /mnt/hd --json --quiet | jq .sources[0].copied
# → 3
bkinc backup ./projetos --dest /mnt/hd --dry-run
# → "a copiar: 3 (1,2 MB)"  e nada escrito no destino
```

**Comando de verificação:**
```bash
pytest tests/e2e/test_json_output.py tests/e2e/test_dry_run.py -q
```

**Critério de aceite:**
- `--json` emite **um** objeto parseável por `json.loads`, inclusive em erro.
- `--dry-run` não cria nem altera nada sob o destino (comparação de snapshot de diretório).
- `--json`+`--quiet` retorna código 2.
- `pip install .` em venv limpo não baixa dependência de terceiros.

**Planos referenciados:** Etapa 6 de `<slug>-code-model.md`; casos T-31–T-36 de `<slug>-test-plan.md`.

**Arquivos criados:**
```text
src/bkinc/adapters/json_reporter.py
src/bkinc/adapters/console_reporter.py
tests/e2e/test_json_output.py
tests/e2e/test_dry_run.py
```

### Armadilhas conhecidas (economizam retrabalho)

- **Windows long paths:** validar `\\?\` cedo (Marco 2) — late demais, refatora o `local_fs`.
- **mtime com precisão de ns vs s:** decidir a granularidade no modelo (Marco 2), senão o planner do Marco 3 recopia tudo por ruído de mtime.
- **`sqlite3` + WAL em HD removível:** WAL deixa `-wal`/`-shm` órfãos quando o HD é ejetado; usar `journal_mode=DELETE` (já decidido no ADR-11).
- **Ctrl+C durante `os.replace`:** tratar `KeyboardInterrupt` no nível do engine (Marco 4), não deixar subir como traceback.
- **Comparação de caminho em Windows:** `casefold` + canonicalização, senão RF-17 gera `source_id` duplicado.

### Resumo

| Marco | O que entrega | Comando de verificação | Dias |
|---|---|---|---|
| 1 | Esqueleto instalável + `--help`/`--version` | `pytest tests/e2e/test_help_and_version.py -q` | 2 |
| 2 | Catálogo + primeiro backup completo | `pytest tests/integration/test_first_backup.py tests/e2e/test_init_and_status.py -q` | 4 |
| 3 | Incremental real (planner + hash) | `pytest tests/unit/test_planner.py tests/integration/test_incremental.py -q` | 3 |
| 4 | Lock, validação e códigos de saída | `pytest tests/e2e/test_exit_codes.py tests/integration/test_lock.py -q` | 3 |
| 5 | `verify` + `restore` + rebuild | `pytest tests/integration/test_verify.py tests/integration/test_restore.py -q` | 3 |
| 6 | `--json`/`--quiet`/`--dry-run` + distribuição | `pytest tests/e2e/test_json_output.py tests/e2e/test_dry_run.py -q` | 2 |

Estimativa total: **~17 dias** de uma pessoa, sequencial.

