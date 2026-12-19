# SPEC — Backup Incremental (Python + Click)

Ferramenta de linha de comando que copia uma ou mais pastas de um computador para um HD externo, copiando **apenas** o que mudou desde o último backup. A peça central da arquitetura é um **índice local em SQLite gravado no destino**, mantido entre execuções, que evita reescanear e recopiar a árvore inteira a cada rodada. É uma ferramenta local e determinística: sem servidor, sem nuvem, sem interface gráfica e sem qualquer recurso de IA/LLM.

> **Premissas assumidas (execução sem usuário interativo).** A entrevista da skill não teve resposta; para não travar, estas decisões foram assumidas e ficam sinalizadas para edição:
> 1. **Pedido explícito**: CLI em Python, backup incremental de pastas locais para um HD externo, **sem IA**. Nada além disso foi pedido.
> 2. **Inferido**: nome do projeto/slug `backup-incremental`, comando instalado `backup`.
> 3. **Inferido**: Python 3.11+ e framework de CLI **Click** (subcomandos e `--help` compostos).
> 4. **Inferido**: índice de controle em **SQLite** no destino (comparação rápida em pastas grandes).
> 5. **Inferido**: público-alvo técnico (analista de TI), uso manual ou por agendador, primariamente Windows, mas código portável.
> 6. **Inferido**: por padrão o destino **não** é apagado (cópia aditiva); espelhamento é opt-in.
> 7. **Inferido**: os RF/NFR marcados como inferidos vieram de `rf-nfr-baseline.md` (categoria **CLI**) e do padrão de mercado para ferramentas de backup.

## Sumário

- [Título + parágrafo de abertura](#título--parágrafo-de-abertura)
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

Copiar a pasta inteira a cada backup é lento, esquenta o HD externo e desperdiça espaço — além de tornar o backup inviável de rodar com frequência. Ferramentas de sincronização de mercado (rsync-like, robocopy) são poderosas, mas exigem memorizar flags frágeis e não mantêm um registro consultável do que foi feito. O que falta é uma ferramenta pequena, previsível e auditável: um comando que copia só o que mudou e diz claramente o que fez.

### Escopo

- **Entra:** backup incremental unidirecional de uma ou mais pastas locais para um destino (HD externo); índice local que persiste entre execuções; resumo de resultado; modo `--dry-run`; filtros de exclusão; códigos de saída distintos por classe de erro; saída legível por máquina.
- **Fica explicitamente fora:** backup em nuvem; versionamento/histórico de arquivos (não é Git); criptografia; interface gráfica; backup bidirecional/sincronização; agendamento embutido (usa o agendador do SO); qualquer recurso de IA/LLM; apagar no destino por padrão (`--delete` é opt-in e pode ficar para depois).

### Usuários

- **Analista de TI / usuário avançado**: roda o backup manualmente ou via agendador, aponta para o HD externo montado e confere o resumo (copiados / ignorados / erros) e o código de saída. Precisa que a operação seja segura de repetir e que erros parciais não interrompam o restante.
- **Script/CI (consumidor não-humano)**: dispara o comando sem interação e lê `--json` para decidir sobre alertas.

---

## 2. ADRs (Decisões de Arquitetura por Etapa)

### 2.1 Onboarding

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-1** | Sem onboarding interativo; na primeira execução sem argumentos, imprimir o `--help` completo com exemplo | É CLI: o usuário chega com um comando em mente; um wizard atrapalharia o uso por agendador |
| **ADR-2** | Nunca abrir prompt interativo: toda pergunta do fluxo tem uma flag equivalente | Permite uso em modo não-interativo por script/CI (baseline CLI) |

### 2.2 Setup Inicial

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-3** | Usar **Click** em vez de `argparse` | Subcomandos (`run`, `verify`), `--help` e validação de tipos saem prontos e testáveis, sem reinventar parsers |
| **ADR-4** | Distribuir via `pip install` e também empacotar binário standalone (PyInstaller) | O usuário final do HD externo pode não ter Python instalado; as duas formas cobrem operador técnico e leigo |
| **ADR-5** | Projeto como pacote `src`-less simples com `pyproject.toml`; tooling `ruff` + `mypy` + `pytest` | Padrão moderno mínimo, sem cerimônia de layout, com tipagem verificada desde o início |

### 2.3 Componentes

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-6** | Separar em quatro blocos: `cli`, `core` (scan/planner/copier), `index` (persistência) e `report` (saída) | Permite testar a lógica de cópia sem tocar em parsing de argumentos nem em I/O de SQLite; cada bloco tem um motivo único para mudar |
| **ADR-7** | O `core` depende da abstração `IndexRepository`, não do SQLite concreto | Inversão de dependência: dá para testar o planejador com um índice em memória e trocar o backend depois |

### 2.4 Frontend

Não se aplica, porque é uma CLI sem interface visual (toda a "interface" é o texto de `--help` e o resumo de saída). Por isso **não há plano `<slug>-design-ux.md`**.

### 2.5 Backend

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-8** | Índice de backup em **SQLite**, gravado no destino (`.backup-index.sqlite`), e não em JSON/pickle | Milhares de arquivos por backup: consultas pontuais e atualização transacional atômica são muito mais simples e seguras que reescrever um JSON inteiro |
| **ADR-9** | Comparação em duas fases: rápido por `(tamanho, mtime)`; conteúdo só quando `--checksum` é passado | Evita hash de todos os arquivos toda execução (caro); o hash fica disponível para verificação profunda sob demanda |
| **ADR-10** | Cópia em duas etapas: gravar em arquivo temporário no destino e depois `os.replace` para o nome final | Uma interrupção no meio da cópia nunca deixa um arquivo de destino truncado se passando por válido |
| **ADR-11** | Índice guarda o estado do que **existe no destino** (não um log de intenções) | A segunda execução compara origem × estado real do destino; idempotência vem de graça |

### 2.6 API

Não se aplica, porque não há API de rede: a ferramenta é 100% local, consumida apenas pela linha de comando (a "interface" é o contrato de flags e o código de saída).

### 2.7 Configurações de PWA

Não se aplica, porque não é PWA nem aplicação web — não há manifest, service worker, cache offline ou instalabilidade.

### 2.8 Testes

Estratégia: **unitário** para `scanner`, `planner` e `copier` (com `IndexRepository` em memória) + **integração** ponta a ponta do comando `run` sobre pastas temporárias (`tmp_path`), incluindo o cenário "roda duas vezes, segunda copia 0". Cobertura mínima alvo: 85% em `core/` e `index/`. Ferramentas: `pytest`, `pytest-cov`, `click.testing.CliRunner`. Plano detalhado: [`backup-incremental-test-plan.md`](backup-incremental-test-plan.md).

---

## 3. Requisitos Funcionais

| ID | Requisito | Critério de aceite |
|---|---|---|
| **RF-01** | Copiar apenas arquivos novos ou alterados desde o último backup, para um destino indicado na linha de comando | Segunda execução sem mudanças copia **0 arquivos** e o resumo mostra `copiados=0` |
| **RF-02** | Aceitar uma ou mais pastas de origem e um destino por flags (`--src` repetível, `--dst`) | `backup run --src ./docs --src ./fotos --dst E:\bkp` copia as duas árvores preservando a estrutura relativa |
| **RF-03** | Preservar a estrutura de diretórios e o `mtime` dos arquivos no destino | Após o backup, a árvore relativa é idêntica à da origem e `mtime` bate byte a byte |
| **RF-04** | Exibir resumo ao final com os contadores copiados / ignorados / erros e bytes transferidos | Resumo impresso com os quatro valores; em sucesso, erros=0 |
| **RF-05** | `--dry-run`: mostrar o que seria copiado, sem escrever nada | Nenhum arquivo, mtime ou linha do índice é alterado no destino |
| **RF-06** | `--exclude <glob>` (repetível): pular arquivos/pastas por padrão | Arquivo que casa o padrão não é copiado nem entra no índice; é contado como ignorado |
| **RF-07** | `--checksum`: comparar conteúdo por hash em vez de só `(tamanho, mtime)` | Arquivo com mesmo tamanho e mtime, mas conteúdo diferente, é detectado como alterado e recopiado |
| **RF-08** | `--delete` (opt-in): remover no destino o que sumiu da origem | Sem a flag, nada é apagado; com a flag, arquivo removido da origem desaparece do destino e do índice |
| **RF-09** | `verify`: comparar origem × destino × índice e relatar divergências, sem copiar | Relatório lista arquivos ausentes/divergentes; código de saída 0 se tudo íntegro |
| **RF-10** | `--help` completo, com um exemplo de uso em cada subcomando | `backup --help`, `backup run --help` e `backup verify --help` listam todas as opções e ≥1 exemplo cada |

**Origem:** RF-01 e RF-02 são **pedidos explícitos** (backup incremental em Python para HD externo). RF-03 a RF-10 são **inferidos do padrão de mercado para CLI** e do domínio de backup — edite ou remova o que não fizer sentido.

---

## 4. Requisitos Não Funcionais

| NFR | Descrição |
|---|---|
| **Saída máquina-legível** | `--json` imprime o resumo como JSON válido (uma linha por execução) e `--quiet` suprime saída não-essencial, permitindo composição em pipeline |
| **Código de saída** | Cada classe de erro tem um `exit code` distinto: `0` sucesso, `1` erro de uso/argumentos, `2` falha parcial (≥1 arquivo falhou), `3` falha total (destino ausente/sem espaço/origem inválida) |
| **Modo não-interativo** | Todas as decisões são supríveis por flag; nenhum prompt bloqueante — executável sob agendador/CI |
| **Idempotência de comando** | Rodar duas vezes com o mesmo input produz o mesmo estado e não corrompe o índice (a 2ª não recopia nada) |
| **Instalação** | Distribuível como `pip install backup-incremental` e como binário standalone (ver ADR-4), decidido já no setup — não deixado para o fim |
| **Resiliência a falha parcial** | Erro em um arquivo (permissão, arquivo travado) não aborta a execução: registra em `erros` e continua; só falhas estruturais (destino ausente, sem espaço) abortam |
| **Desempenho** | Backup de 10.000 arquivos inalterados (só indexação + comparação) conclui em < 15 s em HD USB 3.0; cópia limitada pela largura de banda do disco |
| **Memória** | Processamento em streaming; teto de ~200 MB de RSS independentemente do número de arquivos |
| **Portabilidade** | Windows (primário), macOS e Linux; caminhos com Unicode, espaços e > 260 caracteres (prefixo `\\?\` no Windows) tratados |
| **Segurança** | Não segue links simbólicos por padrão; nunca escreve fora da raiz do destino; sem credenciais ou segredos |
| **Privacidade** | Zero telemetria; nenhum dado sai da máquina do usuário |
| **Observabilidade** | `--verbose` emite log estruturado por arquivo (ação, caminho, motivo de pular) |
| **Nomenclatura e estilo** | PEP 8; `ruff` para lint/format; type hints obrigatórios e verificados por `mypy --strict` |

**Origem:** "Saída máquina-legível", "Código de saída", "Modo não-interativo", "Idempotência de comando" e "Instalação" vêm do **baseline de mercado para CLI**; os demais são inferidos do domínio de backup. Nenhum veio da fala do usuário além de "sem IA".

---

## 5. Regras de Negócio e Casos de Borda

### Regras de Negócio

| Regra | Descrição |
|---|---|
| **RN-01** | O destino não pode ser igual à origem nem estar dentro dela (evita cópia recursiva infinita); nesse caso, aborta com erro de uso antes de escrever qualquer coisa |
| **RN-02** | Por padrão o backup é **aditivo/atualizante**: arquivos removidos da origem **permanecem** no destino; remoção só ocorre com `--delete` |
| **RN-03** | Um arquivo só é considerado "inalterado" (e pulado) quando `tamanho` e `mtime` batem com o índice; com `--checksum`, o hash de conteúdo tem precedência |
| **RN-04** | Arquivos de controle da ferramenta no destino (`.backup-index.sqlite`, temporários `.tmp-*`) nunca são copiados nem indexados |
| **RN-05** | O índice é atualizado **após** cada arquivo copiado com sucesso — uma falha não marca como copiado algo que não foi |

### Casos de Borda

| Cenário | Comportamento esperado |
|---|---|
| Arquivo é alterado durante a cópia (mtime muda entre scan e leitura) | A cópia daquele arquivo falha, entra em `erros`, e a execução segue nos demais; na próxima execução ele é recopiado |
| HD externo desconectado no meio da execução | Erros de I/O por arquivo são registrados; a execução termina com código `2` (parcial) ou `3` (total), sem corromper o índice |
| Sem espaço no destino | Aborta com código `3`, remove o arquivo temporário em curso e **não** grava a linha correspondente no índice |
| Duas instâncias rodando ao mesmo tempo (agendador disparou duas) | Um lock de arquivo sobre o índice impede a segunda: ela aborta imediatamente com mensagem clara e código `1` |
| Arquivo muito grande (> 4 GB) ou caminho > 260 chars no Windows | Copiado em streaming, com prefixo `\\?\` quando necessário; não estoura memória nem trunca o caminho |
| Permissão negada em um arquivo da origem | Registra em `erros` e continua; execução termina com código `2` |
| Origem vazia ou inexistente | Vazia: conclui com `copiados=0`, código `0`. Inexistente: aborta com código `3` |
| Mesmo tamanho e mtime, conteúdo diferente (sem `--checksum`) | Considerado inalterado e pulado — limitação **documentada** no `--help`; use `--checksum` para detectar |
| Link simbólico na origem | Ignorado por padrão (contado como ignorado), pois seguir links pode sair da raiz e duplicar dados |

---

## 6. Design e UX

Não se aplica, porque é uma CLI sem interface visual. A experiência resume-se ao texto de `--help` (claro, com exemplos) e ao resumo final legível — coberta por RF-04, RF-10 e pelo NFR de saída máquina-legível. Portanto **nenhum** `<slug>-design-ux.md` é gerado.

---

## 7. Arquitetura

```
backup_tool/
├── cli/         # parsing de argumentos (Click) e orquestração do fluxo
├── core/        # scanner, planner e copier — a lógica de backup em si
├── index/       # contrato IndexRepository + implementação SQLite
├── report/      # resumo em texto e em JSON
└── tests/       # unitários + integração ponta a ponta
```

Árvore de arquivos detalhada: ver [`backup-incremental-code-model.md`](backup-incremental-code-model.md).

| Parte | Depende de | Não deve depender de |
|---|---|---|
| `cli` | `core`, `index`, `report` | — |
| `core` | `index` (só via `IndexRepository`), `core.models` | `cli`, `report` |
| `index` | `core.models` | `cli`, `core` (lógica), `report` |
| `report` | `core.models` | `cli`, `index` |

---

## 8. Modelagem de Código

Paradigma predominantemente funcional com dataclasses imutáveis para os modelos de dados (`FileEntry`, `RunSummary`); classes apenas onde há estado ou colaboração (`Scanner`, `Planner`, `Copier`, `SqliteIndex`). Tipagem estática obrigatória e verificada com `mypy --strict`; dependências por injeção (o `Planner` recebe um `IndexRepository`). Plano detalhado e autoexecutável: [`backup-incremental-code-model.md`](backup-incremental-code-model.md).

---

## 9. Modelagem de Dados

Persistência própria mínima: um único arquivo **SQLite** no destino (`.backup-index.sqlite`) com as tabelas `indexed_file` (estado de cada arquivo já copiado) e `backup_run` (histórico resumido de execuções). Normalização intencional baixa — é um índice de controle, não um banco de negócio. Plano detalhado e autoexecutável: [`backup-incremental-data-model.md`](backup-incremental-data-model.md).

---

## 10. Estratégia de Entregas por Fases (Milestones)

### Marco 1 — Backup incremental funcional (origem → destino)

**O que o usuário vê:**
```bash
backup run --src ./docs --dst E:\bkp
# → Copiados: 42, Ignorados: 0, Erros: 0 (1.3 MB)
```

**Comando de verificação:**
```bash
pytest tests/test_backup_e2e.py -k "first_run"
```

**Critério de aceite:**
- Uma execução copia a árvore completa preservando estrutura e `mtime`
- Segunda execução sem mudanças imprime `Copiados: 0`

**Planos referenciados:** Etapa 1 e 2 de `backup-incremental-code-model.md` + Etapa 1 de `backup-incremental-data-model.md` + casos T-01 a T-05 de `backup-incremental-test-plan.md`

**Arquivos criados:**
```
backup_tool/cli/main.py
backup_tool/cli/options.py
backup_tool/core/models.py
backup_tool/core/scanner.py
backup_tool/core/planner.py
backup_tool/core/copier.py
backup_tool/index/repository.py
backup_tool/index/sqlite_index.py
backup_tool/report/text_reporter.py
```

### Marco 2 — Índice persistente e retomada sem reindexar

**O que o usuário vê:**
```bash
backup run --src ./docs --dst E:\bkp    # 1ª vez: Copiados: 1200
backup run --src ./docs --dst E:\bkp    # 2ª vez: Copiados: 0, Ignorados: 1200
# → tempo da 2ª execução muito menor que a 1ª
```

**Comando de verificação:**
```bash
pytest tests/test_planner.py tests/test_sqlite_index.py
```

**Critério de aceite:**
- O arquivo `.backup-index.sqlite` existe no destino e tem uma linha por arquivo copiado
- Com o índice presente, a 2ª execução pula 100% dos arquivos inalterados

**Planos referenciados:** Etapa 3 de `backup-incremental-code-model.md` + Etapa 2 de `backup-incremental-data-model.md` + casos T-06 a T-09 de `backup-incremental-test-plan.md`

**Arquivos criados:**
```
backup_tool/index/sqlite_index.py   # (evolução: schema + lock)
```

**Arquivos modificados:**
```
backup_tool/core/planner.py
backup_tool/cli/main.py
```

### Marco 3 — Robustez de operação (dry-run, exclusões, JSON, códigos de saída, lock)

**O que o usuário vê:**
```bash
backup run --src ./docs --dst E:\bkp --exclude "*.tmp" --json
# → {"copiados":40,"ignorados":2,"erros":0,"bytes":1300000}
# → status 0 na saída do shell
```

**Comando de verificação:**
```bash
pytest tests/test_cli.py -k "dry_run or exclude or json or exit_code or lock"
```

**Critério de aceite:**
- `--dry-run` não altera nenhum arquivo nem o índice
- `--json` emite JSON válido e o processo termina com o código de saída correto por classe de erro
- Duas instâncias concorrentes: a segunda aborta com código `1` sem corromper o índice

**Planos referenciados:** Etapa 4 de `backup-incremental-code-model.md` + casos T-10 a T-16 de `backup-incremental-test-plan.md`

**Arquivos modificados:**
```
backup_tool/cli/main.py
backup_tool/cli/options.py
backup_tool/core/copier.py
backup_tool/report/json_reporter.py   # novo
```

### Marco 4 — Verificação por checksum e empacotamento

**O que o usuário vê:**
```bash
backup verify --src ./docs --dst E:\bkp --checksum
# → OK: 1200 arquivos íntegros, 0 divergências
backup run --src ./docs --dst E:\bkp --checksum
# → detecta e recopia arquivo com mesmo tamanho/mtime e conteúdo diferente
```

**Comando de verificação:**
```bash
pytest tests/test_copier.py -k checksum && mypy --strict backup_tool && python -m build
```

**Critério de aceite:**
- `verify` relata divergências sem copiar e retorna código `0` quando tudo íntegro
- `mypy --strict` passa sem erros e o pacote empacota (`pip install`/PyInstaller)

**Planos referenciados:** Etapa 5 de `backup-incremental-code-model.md` + casos T-17 a T-20 de `backup-incremental-test-plan.md`

**Arquivos criados:**
```
backup_tool/report/json_reporter.py
pyproject.toml
```

**Arquivos modificados:**
```
backup_tool/core/copier.py
backup_tool/cli/main.py
```

**Armadilhas conhecidas:**
- Comparar por `mtime` cru falha entre sistemas de arquivos com resolução diferente (FAT32/exFAT no HD externo arredonda para 2 s): normalizar para segundos antes de comparar.
- `os.replace` em volume exFAT funciona, mas renomear entre volumes não; garantir que o temporário fica **no destino**.

| Marco | O que entrega | Comando de verificação | Dias |
|---|---|---|---|
| 1 | Backup incremental funcional | `pytest tests/test_backup_e2e.py -k "first_run"` | 3 |
| 2 | Índice persistente e retomada | `pytest tests/test_planner.py tests/test_sqlite_index.py` | 2 |
| 3 | Robustez (dry-run, exclusões, JSON, exit codes, lock) | `pytest tests/test_cli.py -k "dry_run or exclude or json or exit_code or lock"` | 3 |
| 4 | Checksum + empacotamento | `pytest tests/test_copier.py -k checksum && mypy --strict backup_tool && python -m build` | 2 |
