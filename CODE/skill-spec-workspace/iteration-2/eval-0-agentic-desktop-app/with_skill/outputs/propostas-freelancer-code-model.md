# Modelagem de Código — Propostas Freelancer

Paradigma OOP com funções puras no cálculo de orçamento/sanitização.
`mypy --strict` em `dominio/` e `agentes/`; PEP 8 com `ruff`. Os Protocolos
existem só nas fronteiras reais de variação (DIP): **FonteDeEmails**,
**PublicadorDeEventos**, **LimiteDeExecucao** — as demais dependências são
classes concretas injetadas. Nada de interface para tudo (ISP).

---

## Árvore de Arquivos Detalhada

```
propostas_freelancer/
├── __main__.py               # entry point: monta AppState + inicia flet.app
├── ui/
│   ├── app.py                # roteamento entre views; injeta ServicoAnalise
│   ├── estado.py             # AppState reativo (observável), sem SDK
│   ├── views/
│   │   ├── onboarding.py     # assistente de conta IMAP + chave de IA (ADR-1)
│   │   ├── pipeline.py       # lista de propostas por status (RF-07/RF-11)
│   │   ├── clientes.py       # lista de clientes e threads vinculadas
│   │   ├── thread.py         # mensagens + painel de resumo com streaming
│   │   ├── configuracoes.py  # provedor/modelo/limites (RF-12)
│   │   └── execucoes.py      # histórico de execuções (RF-14)
│   └── componentes/
│       ├── resumo.py         # PainelResumo (texto incremental + evidências)
│       ├── barra_execucao.py # BarraExecucaoAgente (agente ativo + cancelar)
│       └── cartao_proposta.py# CartaoProposta (status, valor, prazo)
├── dominio/
│   ├── entidades.py          # Cliente, Proposta, Thread, Mensagem, Resumo...
│   ├── ports.py              # Protocolos: FonteDeEmails, PublicadorDeEventos, LimiteDeExecucao
│   ├── esquemas.py           # schemas Pydantic de output do modelo (ResumoProposta, Fato)
│   ├── servicos.py           # ServicoAnalise, ServicoClientes, ServicoPropostas (fachadas)
│   ├── analise.py            # AnaliseThread: ciclo importar→orquestrar→persistir
│   ├── sincronizador.py      # SincronizadorEmails (dedup, agrupamento em thread)
│   ├── orcamento.py          # OrcamentoExecucao (implementa LimiteDeExecucao)
│   ├── sanitizacao.py        # SanitizadorConteudo (HTML→texto, flag injection)
│   └── exportacao.py         # ExportadorResumo (Markdown/CSV) (RF-16)
├── agentes/
│   ├── provedor.py           # ÚNICO módulo que importa `openai` (ADR-11/12)
│   ├── agentes.py            # FabricaAgentes: Triagem, Analista, Redator
│   ├── tools.py              # buscar_thread, ler_mensagem, salvar_fato, registrar_resumo
│   └── orquestrador.py       # OrquestradorAnalise: Runner + stream_run → eventos (ADR-6/15)
└── infra/
    ├── db.py                 # engine SQLite + PRAGMA foreign_keys=ON por conexão
    ├── repositorios.py       # RepositorioClientes/Propostas/Threads/Mensagens/Resumos/Execucoes
    ├── imap.py               # ClienteIMAP (FonteDeEmails, read_only=True) (ADR-14)
    ├── keyring_segredos.py   # CustodiaSegredos (senha IMAP, API key) (ADR-5/RN-07)
    └── config.py             # CarregadorConfig (.env + Configuracao)
tests/
├── test_clientes.py
├── test_propostas.py
├── test_sincronizacao.py
├── test_tools_agente.py
├── test_analise_thread.py
├── test_reanalise.py
├── test_config.py
├── test_export.py
└── fakes/
    ├── fonte_emails_fake.py  # implementa FonteDeEmails sem rede
    └── provedor_ia_fake.py   # respostas gravadas, sem chamar LLM
```

Única fonte da árvore completa — a seção 7 da spec principal só mostra o
nível alto.

---

## Protocolos/Interfaces

```python
class FonteDeEmails(Protocol):
    """Contrato SÓ de leitura (ISP): o app não envia e-mail na v1."""
    def listar_threads(self, desde: datetime) -> Iterable[ThreadBruta]: ...
    def baixar_mensagens(self, thread_id: str) -> Iterable[MensagemBruta]: ...


class PublicadorDeEventos(Protocol):
    """Consumido pela UI (adapta evento→estado Flet) e pelos testes (captura)."""
    def publicar(self, evento: EventoExecucao) -> None: ...


class LimiteDeExecucao(Protocol):
    """Orçamento de turnos/tokens (ADR-16); variação: fixo vs. por modelo."""
    def excedido(self, turnos: int, tokens: int) -> bool: ...
```

---

## Classes e Hierarquia

```
ServicoAnalise                 # fachada única que a UI conhece (ADR-9)
├── AnaliseThread              # executa o ciclo de análise de uma thread
└── SincronizadorEmails        # importa e agrupa mensagens em threads

OrquestradorAnalise            # única camada agêntica (ADR-6); usa Runner/stream_run
└── FabricaAgentes
    ├── AgenteTriagem          # classifica: proposta? dúvida? fechamento?
    ├── AgenteAnalista         # extrai fatos/valores via tools salvar_fato
    └── AgenteRedator          # redige o resumo; chama registrar_resumo

OrcamentoExecucao              # implementa LimiteDeExecucao (contador turnos/tokens)
SanitizadorConteudo            # HTML→texto, detecta conteúdo suspeito (ADR-17)
ExportadorResumo               # Markdown/CSV

ClienteIMAP                    # implementa FonteDeEmails (infra)
PublicadorFlet                 # implementa PublicadorDeEventos (ui) — adapta p/ AppState
CustodiaSegredos               # interface com keyring (infra)
```

---

## Métodos Centrais

| Classe.método | Assinatura | Contrato |
|---|---|---|
| `ServicoAnalise.analisar_thread` | `(thread_id: int, cancelamento: CancelToken) -> Resumo` | Orquestra uma análise; publica eventos incrementalmente via `PublicadorDeEventos`; nunca lança stack trace para a UI (devolve `Resumo` com status de erro) |
| `ServicoAnalise.cancelar` | `(execucao_id: int) -> None` | Sinaliza o token; a execução encerra em ≤ 2 s e **não** sobrescreve resumo anterior (RF-10/RN-08) |
| `OrquestradorAnalise.executar` | `(entrada: EntradaAnalise, eventos: PublicadorDeEventos) -> ResultadoExecucao` | Cria o `Runner` sobre o histórico reconstruído; traduz o `stream_run` em `EventoExecucao` (ADR-15); checa `LimiteDeExecucao` a cada turno e para ao exceder (ADR-16) |
| `OrquestradorAnalise.retomar` | `(execucao_id: int) -> ResultadoExecucao` | Reconstrói o histórico (`to_input_list()`) e passa ao **mesmo** agente (ADR-18) — único uso legítimo |
| `tools.registrar_resumo` | `(payload: ResumoProposta, contexto: RunContextWrapper) -> str` | Ponto único de validação (ADR-19): rejeita e devolve erro ao modelo se o schema não validar; persiste só quando válido |
| `tools.salvar_fato` | `(chave: str, valor: str, contexto) -> str` | Grava fato no contexto da execução (`FatoThread`); nunca publica evento nem chama modelo |
| `tools.ler_mensagem` | `(message_id: str) -> MensagemBruta` | Devolve o corpo **sanitizado**; nunca o HTML bruto (ADR-17) |
| `SincronizadorEmails.sincronizar` | `(desde: datetime) -> ResumoSincronizacao` | Importa, deduplica por `Message-ID` e agrupa em threads; marca `parcial=True` em interrupção |
| `SincronizadorEmails._vincular_cliente` | `(remetente: str) -> int \| None` | Casa domínio/e-mail com `Cliente.emails`; `None` → "Não atribuída" (RN-01) |
| `SanitizadorConteudo.limpar` | `(html: str) -> TextoLimpo` | Remove tags/scripts, neutraliza links remotos, marca `suspeito=True` em padrões de injection (caso de borda) |
| `OrcamentoExecucao.excedido` | `(turnos: int, tokens: int) -> bool` | True quando `turnos >= MAX_TURNOS` (12) ou `tokens >= TOKEN_MAXIMO_TOTAL` |
| `AnaliseThread.deve_reanalisar` | `(thread: Thread) -> bool` | True só se existir mensagem com `Message-ID` não visto desde o último resumo (RF-13/RN-04) |
| `ExportadorResumo.exportar` | `(resumo: Resumo, formato: Formato) -> Path` | Gera `.md`/`.csv` legível; nunca inclui segredos (RN-07) |
| `CustodiaSegredos.obter` | `(chave: str) -> str \| None` | Lê do keyring do SO; jamais retorna segredo em log/export (ADR-5/RN-07) |

---

## Design Patterns Aplicados

| Pattern | Onde | Por quê |
|---|---|---|
| **Ports & Adapters** | `dominio/ports.py` + `infra/imap.py`, `ui` publisher | Permite testar o núcleo com fakes, sem rede nem LLM (ADR-7) |
| **Factory** | `FabricaAgentes` | Monta os `Agent` do SDK com tools e prompts certos; UI nunca constrói agente |
| **Observer** | `OrquestradorAnalise` → `PublicadorDeEventos` | Streaming do SDK vira evento de domínio num ponto só (ADR-15) |
| **Repository** | `infra/repositorios.py` | Isola SQL do domínio; troca de banco não toca regra |
| **Strategy** | `LimiteDeExecucao` (fixo vs. por modelo) | Orçamento varia por configuração sem `if` no meio da orquestração |

---

## Ordem de Implementação

### Etapa 1 — Núcleo de domínio e persistência
**Arquivos:** `dominio/entidades.py`, `dominio/servicos.py` (ServicoClientes,
ServicoPropostas), `infra/db.py`, `infra/repositorios.py` (Clientes,
Propostas), `ui/estado.py`, `ui/views/pipeline.py`.
**Depende de:** Etapa 1 de `propostas-freelancer-data-model.md`.

### Etapa 2 — Portas e ingestão de e-mail
**Arquivos:** `dominio/ports.py`, `dominio/sanitizacao.py`,
`dominio/sincronizador.py`, `infra/imap.py`,
`tests/fakes/fonte_emails_fake.py`, `ui/views/onboarding.py`,
`ui/views/clientes.py`.
**Depende de:** Etapa 1 + Etapa 2 de `propostas-freelancer-data-model.md`.

### Etapa 3 — Orquestração agêntica
**Arquivos:** `agentes/provedor.py`, `agentes/agentes.py`,
`agentes/tools.py`, `agentes/orquestrador.py`, `dominio/orcamento.py`,
`dominio/esquemas.py`, `dominio/analise.py`,
`tests/fakes/provedor_ia_fake.py`, `ui/componentes/resumo.py`,
`ui/componentes/barra_execucao.py`, `ui/views/thread.py`.
**Depende de:** Etapa 2 + Etapa 3 de `propostas-freelancer-data-model.md`.

### Etapa 4 — Reanálise, config e exportação
**Arquivos:** `dominio/exportacao.py`, `infra/config.py`,
`infra/keyring_segredos.py`, `ui/views/configuracoes.py`,
`ui/views/execucoes.py`.
**Depende de:** Etapa 3 + Etapa 4 de `propostas-freelancer-data-model.md`.

### Etapa 5 — Empacotamento e observabilidade de custo
**Arquivos:** `propostas_freelancer.spec`, `.github/workflows/ci.yml`, ajustes
de `ui/views/execucoes.py` para expor agente final/turnos/tokens (RF-14).
**Depende de:** Etapa 4.
