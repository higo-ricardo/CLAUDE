# Modelagem de Código — Proposta Tracker

Segue **PEP 8** e **SOLID** deliberadamente, com foco em **DIP** (o núcleo
depende de abstrações — `Protocol` — e não de SQLAlchemy, IMAP ou
`openai-agents`) e **ISP** (cada porta expõe só o que o seu consumidor usa; a
porta `RunnerAgente` não vaza a API do SDK). Interfaces só existem onde há
**variação real** de implementação (provedor de e-mail, runner de agentes,
repositórios) — nada de interface por interface.

Tipagem: `mypy --strict` em `dominio/` e `aplicacao/`; modo normal em `ui/` e
`infra/` (ADR-08). Entidades de domínio são imutáveis por convenção
(`frozen=True` onde fizer sentido); nomes de código em **inglês** para
tipos/funções públicas de biblioteca padrão-adjacente e em **pt-BR** para
termos do domínio (consistente com o data-model).

---

## Árvore de Arquivos Detalhada

Única fonte da árvore completa — a seção 7 da spec principal mostra só o nível
alto.

```
proposta_tracker/
├── principal.py                        # composition root: monta adapters reais e injeta portas; inicia Flet
├── dominio/
│   ├── __init__.py
│   ├── enums.py                        # StatusProposta, Origem
│   ├── cliente.py                      # entidade Cliente (regras puras: normalizar domínio)
│   ├── thread.py                       # entidade Thread + agrupamento por Referências
│   ├── mensagem.py                     # entidade Mensagem + id sintético determinístico
│   ├── proposta.py                     # entidade Proposta + transições válidas de status
│   ├── resumo.py                       # entidade ResumoThread + validação de tamanho
│   └── excecoes.py                     # ErroTransitorio, ErroDefinitivo, ErroValidacaoSaida
├── aplicacao/
│   ├── __init__.py
│   ├── portas.py                       # ProvedorEmail, RunnerAgente, repositórios (Protocols)
│   ├── servico_sincronizacao.py        # caso de uso: buscar, deduplicar, agrupar, persistir
│   ├── servico_analise_thread.py       # caso de uso: montar entrada, chamar runner, aplicar output
│   ├── servico_propostas.py            # listar/filtrar/detalhar/mudar status/reatribuir
│   ├── servico_clientes.py             # CRUD de clientes + vínculo manual
│   ├── servico_configuracao.py         # leitura/escrita de config e teste de credenciais
│   ├── servico_busca.py                # busca textual (FTS5) e montagem de resultados
│   ├── servico_exportacao.py           # orquestra exportadores CSV/Markdown
│   └── eventos.py                      # dataclasses de evento de domínio (sincronização/análise)
├── agentes/
│   ├── __init__.py
│   ├── provedor_openai.py              # ÚNICO arquivo que importa openai/agents (ADR-20)
│   ├── agente_triagem.py               # Agent de Triagem (comercial? qual cliente?)
│   ├── agente_analista.py              # Agent Analista (resumo + status + próxima ação)
│   ├── ferramentas.py                  # @function_tool: salvar_resumo, registrar_status, vincular_thread, consultar_historico
│   ├── orquestrador.py                 # OrquestradorAgente: roda o Runner, aplica MAX_TURNOS/TOKEN_MAXIMO_TOTAL, observa stream
│   ├── tradutor_eventos.py             # stream (raw_response) -> EventoAgente de domínio
│   ├── modelos_saida.py                # schemas Pydantic do structured output (contrato de validação)
│   └── prompts/
│       ├── triagem.md
│       └── analista.md
├── infra/
│   ├── __init__.py
│   ├── config.py                       # ConfiguracaoApp (pydantic-settings) + ConfiguracaoIA central (ADR-31)
│   ├── cofre_credenciais.py            # CofreKeyring: get/set/delete no keyring do SO (ADR-03)
│   ├── db.py                           # engine SQLModel, sessão, caminho do arquivo SQLite
│   ├── migrador.py                     # runner PRAGMA user_version (ADR-30)
│   ├── migracoes/
│   │   ├── 001_inicial.sql
│   │   ├── 002_threads.sql
│   │   ├── 003_propostas.sql
│   │   └── 004_notas_busca.sql
│   ├── provedor_imap.py                # ProvedorIMAP: implementa ProvedorEmail (somente leitura, ADR-29)
│   ├── repositorios/
│   │   ├── clientes.py
│   │   ├── threads.py
│   │   ├── mensagens.py
│   │   ├── propostas.py
│   │   ├── historico_status.py
│   │   ├── resumos.py
│   │   ├── execucoes_agente.py
│   │   ├── configuracao.py
│   │   └── busca.py
│   ├── exportadores/
│   │   ├── csv.py
│   │   └── markdown.py
│   ├── logs.py                         # logging estruturado JSON com correlation-id por execução
│   └── relogio.py                      # RelogioUTC (injeção de tempo para testes)
├── ui/
│   ├── __init__.py
│   ├── app.py                          # App Flet: janela, tema, navegação, EstadoApp
│   ├── estado.py                       # EstadoApp (imutável-por-convenção) + ações
│   ├── tokens.py                       # cores, espaçamento, tipografia (ADR-17)
│   ├── fila_ui.py                      # fila de eventos consumida no event loop (ADR-16)
│   ├── telas/
│   │   ├── onboarding.py
│   │   ├── funil.py
│   │   ├── proposta_detalhe.py
│   │   ├── clientes.py
│   │   ├── diagnostico.py
│   │   └── configuracoes.py
│   └── componentes/
│       ├── cartao_proposta.py
│       ├── indicador_status.py
│       ├── barra_progresso_sync.py
│       ├── estado_vazio.py
│       └── dialogo_erro.py
└── tests/
    ├── unit/
    │   ├── test_dominio_thread.py
    │   ├── test_dominio_proposta.py
    │   └── test_dominio_mensagem.py
    ├── integration/
    │   ├── test_sincronizacao.py
    │   ├── test_analise_thread.py
    │   ├── test_repositorios.py
    │   └── test_migrador.py
    ├── e2e/
    │   ├── test_onboarding.py
    │   ├── test_funil_e_correcao.py
    │   ├── test_notas_busca_export.py
    │   └── test_instalacao_limpa.py
    ├── fakes/
    │   ├── provedor_email_fake.py
    │   ├── runner_agente_fake.py
    │   └── keyring_memoria.py
    └── fixtures/
        ├── respostas_llm/*.json         # gravação/replay (ADR-34)
        └── caixa_teste/*.eml
```

---

## Protocolos/Interfaces

```python
from typing import Protocol, Iterable, Sequence
from datetime import datetime

from proposta_tracker.dominio.thread import Thread
from proposta_tracker.dominio.mensagem import Mensagem
from proposta_tracker.dominio.proposta import Proposta
from proposta_tracker.dominio.resumo import ResumoThread
from proposta_tracker.agentes.modelos_saida import ResultadoAnalise


class ProvedorEmail(Protocol):
    """Fronteira com o servidor de e-mail. Somente leitura por contrato (RN-02)."""
    def listar_threads(self, desde: datetime, limite: int) -> Iterable[tuple[str, Sequence[str]]]: ...
    def buscar_mensagens(self, ids: Sequence[str]) -> Sequence[Mensagem]: ...
    def testar_conexao(self, credenciais: "CredenciaisEmail") -> None: ...


class RunnerAgente(Protocol):
    """Única porta para a camada agêntica. Esconde o SDK (ADR-20/ISP:
    não expõe Agent, Runner nem tipos do SDK)."""
    def analisar_thread(self, entrada: "EntradaAnalise", contexto: "ContextoExecucao") -> ResultadoAnalise: ...
    def estimar_tokens(self, entrada: "EntradaAnalise") -> int: ...


class RepositorioThreads(Protocol):
    def por_id(self, thread_id: int) -> Thread | None: ...
    def sem_analise(self, limite: int) -> Sequence[Thread]: ...
    def salvar(self, thread: Thread) -> Thread: ...


class RepositorioPropostas(Protocol):
    def listar(self, filtro: "FiltroPropostas") -> Sequence[Proposta]: ...
    def por_id(self, proposta_id: int) -> Proposta | None: ...
    def salvar(self, proposta: Proposta) -> Proposta: ...
    def registrar_status(self, evento: "HistoricoStatus") -> None: ...


class RepositorioResumos(Protocol):
    def ativo_por_thread(self, thread_id: int) -> ResumoThread | None: ...
    def salvar_nova_versao(self, resumo: ResumoThread) -> ResumoThread: ...


class CofreCredenciais(Protocol):
    def get(self, chave: str) -> str | None: ...
    def set(self, chave: str, valor: str) -> None: ...
    def delete(self, chave: str) -> None: ...
```

Só existem as portas acima porque há **duas implementações reais** de cada uma
(real + dublê de teste) e mais de um consumidor. `RelogioUTC` e o
`RepositorioConfiguracao` seguem o mesmo critério.

---

## Classes e Hierarquia

```
ExcecaoDominio(Exception)
├── ErroTransitorio       # 429/5xx/timeout -> retry com backoff (ADR-28)
├── ErroDefinitivo        # 4xx (exceto 429)/auth -> propaga direto
└── ErroValidacaoSaida    # schema Pydantic inválido -> devolvido ao modelo

ServicoBase                 # recebe dependências por construtor (injeção)
├── ServicoSincronizacao    # ProvedorEmail + repos + RelogioUTC
├── ServicoAnaliseThread    # RunnerAgente + repos + RelogioUTC
├── ServicoPropostas        # RepositorioPropostas + RepositorioClientes
├── ServicoClientes         # RepositorioClientes
├── ServicoConfiguracao     # CofreCredenciais + RepositorioConfiguracao
├── ServicoBusca            # RepositorioBusca
└── ServicoExportacao       # ExportadorCSV + ExportadorMarkdown

ExportadorBase(Protocol)     # uma implementação por formato
├── ExportadorCSV
└── ExportadorMarkdown

ProvedorEmail(Protocol)
└── ProvedorIMAP            # infra, somente leitura

RunnerAgente(Protocol)
└── OrquestradorAgente      # implementação concreta; usa ProvedorOpenAI internamente
        └── ProvedorOpenAI  # encapsula openai/agents; único import do SDK (ADR-20)

OrquestradorAgente          # decide o fluxo (ADR-12):
  ├── monta entrada (janela + compactação, ADR-27)
  ├── executa Triagem -> handoff -> Analista (ADR-23)
  ├── aplica MAX_TURNOS / TOKEN_MAXIMO_TOTAL (ADR-25)
  ├── observa stream -> TradutorEventos -> EventoAgente (ADR-22)
  └── valida output na tool final (ADR-26)
```

---

## Métodos Centrais

| Classe.método | Assinatura | Contrato |
|---|---|---|
| `ServicoSincronizacao.sincronizar` | `(janela_dias: int, on_progresso: Callable[[int,int], None] \| None) -> Sincronizacao` | Busca por janela, deduplica por `message_id` (RN-03), agrupa e persiste em transação; **não faz retry próprio** — isso é do adapter de rede; emite eventos de progresso |
| `ServicoSincronizacao._agrupar` | `(mensagens: Sequence[Mensagem]) -> Sequence[Thread]` | Agrupa por `References`/`In-Reply-To`; mensagem sem cabeçalho gera `id_sintetico` determinístico (caso de borda) |
| `ServicoAnaliseThread.analisar` | `(thread_id: int) -> ResumoThread` | Monta entrada, chama `RunnerAgente`, aplica output **respeitando precedência manual** (RN-05): nunca sobrescreve status/vínculo de origem `humano` sem confirmar; salva nova versão (RN-08) |
| `ServicoAnaliseThread._entrada_para_agente` | `(thread: Thread) -> EntradaAnalise` | Aplica janela deslizante + compactação com teto de caracteres (ADR-27); marca `janela_truncada` |
| `OrquestradorAgente.analisar_thread` | `(entrada: EntradaAnalise, contexto: ContextoExecucao) -> ResultadoAnalise` | Executa o `Runner` do SDK; checa orçamento a **cada turno** (ADR-25); ao estourar, levanta `ErroDefinitivo("orcamento_excedido")` sem substituir resumo válido (RN-12) |
| `OrquestradorAgente._observar` | `(stream: Iterator[EventoSdk]) -> None` | Traduz cada item do stream em `EventoAgente` (turno/tool/handoff/validação); **tools nunca publicam** (ADR-22) |
| `ferramentas.salvar_resumo` | `(ctx: RunContextWrapper, resumo: str, pontos: list[str], proxima_acao: str) -> dict` | `@function_tool` final: valida schema com Pydantic e devolve erro ao modelo se inválido (ADR-26); persiste só no contexto injetado, não publica evento |
| `ferramentas.registrar_status` | `(ctx: RunContextWrapper, status: StatusProposta, confianca: float) -> dict` | Rejeita `confianca` fora de [0,1]; se vínculo/status for `humano`, grava apenas **sugestão** (RN-05) |
| `ProvedorIMAP.buscar_mensagens` | `(ids: Sequence[str]) -> Sequence[Mensagem]` | Somente comandos de leitura; normaliza HTML→texto; marca `corpo_truncado`; falha de auth → `ErroDefinitivo` (RF-18, caso de borda) |
| `ServicoPropostas.aplicar_status` | `(proposta_id: int, novo: StatusProposta, origem: Origem, motivo: str) -> Proposta` | Toda mudança grava `HistoricoStatus` (RN-06); se `origem=ia` e atual é `humano`, salva sugestão em vez de mudar |
| `ServicoPropostas.reatribuir_thread` | `(thread_id: int, cliente_id: int, proposta_id: int \| None) -> Thread` | Muda vínculo, marca `origem_vinculo=humano`, limpa `vinculo_ambiguo` (RN-01, RN-05) |
| `ServicoExportacao.exportar` | `(filtro: FiltroPropostas, formato: str, destino: Path) -> Path` | Nunca inclui segredos (RN-09); uma linha por proposta do filtro (RF-13) |
| `Migrador.aplicar` | `(engine: Engine) -> int` | Lê `PRAGMA user_version`, aplica scripts pendentes em transação por arquivo, faz backup `.pre-vN.bak`, retorna a versão final (ADR-30) |
| `TradutorEventos.traduzir` | `(item_sdk: object) -> EventoAgente \| None` | Único ponto que conhece o formato bruto do SDK; devolve `None` para itens sem valor de auditoria |

Regra de retry (ADR-28): **nenhum serviço de aplicação faz retry por conta
própria** — o `ProvedorIMAP` e o `ProvedorOpenAI` tratam transitório; os
serviços apenas distinguem `ErroTransitorio` de `ErroDefinitivo` para reportar.

---

## Design Patterns Aplicados

| Pattern | Onde | Por quê |
|---|---|---|
| **Ports & Adapters (Hexagonal)** | `aplicacao/portas.py` vs. `infra/`, `agentes/` | Núcleo testável sem rede/banco/SDK (ADR-11) |
| **Adapter** | `ProvedorIMAP`, `ProvedorOpenAI` | Isola IMAP e `openai-agents`; troca de provedor = 1 arquivo (ADR-20/ADR-29) |
| **Repository** | `infra/repositorios/*` | Domínio não conhece SQLModel/transação |
| **Strategy** | `ExportadorCSV`/`ExportadorMarkdown` | Formatos de exportação intercambiáveis (RF-13) |
| **Facade (Application Service)** | `Servico*` | UI chama um caso de uso, não orquestra repositórios |
| **Observer** | `OrquestradorAgente._observar` + `TradutorEventos` | Execução agêntica → eventos de domínio em ponto único (ADR-22) |
| **Composition Root** | `principal.py` | Único lugar que instancia implementações concretas (ADR-13) |

---

## Ordem de Implementação

### Etapa 1 — Esqueleto, configuração e UI mínima

**Arquivos:** `principal.py`, `dominio/enums.py`, `dominio/excecoes.py`,
`aplicacao/portas.py` (assinaturas vazias), `infra/config.py`,
`infra/cofre_credenciais.py`, `infra/db.py`, `infra/migrador.py`,
`infra/migracoes/001_inicial.sql`, `ui/app.py`, `ui/estado.py`,
`ui/tokens.py`, `ui/fila_ui.py`, `ui/telas/onboarding.py`,
`tests/fakes/keyring_memoria.py`.
**Depende de:** nenhuma.

### Etapa 2 — Sincronização e agrupamento

**Arquivos:** `dominio/{cliente,thread,mensagem}.py`,
`aplicacao/servico_sincronizacao.py`, `aplicacao/eventos.py`,
`infra/provedor_imap.py`, `infra/repositorios/{clientes,threads,mensagens}.py`,
`infra/migracoes/002_threads.sql`, `ui/telas/clientes.py`,
`tests/fakes/provedor_email_fake.py`.
**Depende de:** Etapa 1.

### Etapa 3 — Camada agêntica e análise de thread

**Arquivos:** `dominio/{proposta,resumo}.py`, `agentes/modelos_saida.py`,
`agentes/prompts/*`, `agentes/ferramentas.py`,
`agentes/{agente_triagem,agente_analista}.py`, `agentes/tradutor_eventos.py`,
`agentes/orquestrador.py`, `agentes/provedor_openai.py`,
`aplicacao/servico_analise_thread.py`,
`infra/repositorios/{propostas,historico_status,resumos,execucoes_agente}.py`,
`infra/migracoes/003_propostas.sql`, `tests/fakes/runner_agente_fake.py`.
**Depende de:** Etapa 2 (threads/mensagens + FK).

### Etapa 4 — Funil, detalhe e correção humana

**Arquivos:** `aplicacao/servico_{propostas,clientes}.py`,
`ui/telas/{funil,proposta_detalhe}.py`,
`ui/componentes/{cartao_proposta,indicador_status}.py`.
**Depende de:** Etapa 3.

### Etapa 5 — Notas, busca, exportação e diagnóstico

**Arquivos:** `aplicacao/servico_{busca,exportacao}.py`,
`infra/repositorios/busca.py`, `infra/exportadores/{csv,markdown}.py`,
`infra/migracoes/004_notas_busca.sql`,
`ui/telas/{diagnostico,configuracoes}.py`, `infra/logs.py`.
**Depende de:** Etapa 3.

### Etapa 6 — Empacotamento

**Arquivos:** `proposta_tracker.spec`, ajustes em `principal.py`
(resolução de caminho empacotado).
**Depende de:** Etapas 1-5.
