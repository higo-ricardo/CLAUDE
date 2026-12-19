# Modelagem de Código — PropostaFlow

Paradigma **OOP pragmática**, tipagem estática obrigatória em `core`, `agents`,
`data` e `integrations` (checada com `mypy --strict` no CI). PEP 8 +
SOLID deliberadamente: **SRP** (um caso de uso por classe), **DIP** (o `core`
depende de `Protocol`s, não das implementações de e-mail/IA/banco) e **ISP**
(só três fronteiras de variação real viram interface — persistência, fonte de
e-mail e serviço de IA; nada de `Protocol` para tudo). Este arquivo é a **única
fonte da árvore de arquivos completa** — a seção 7 da spec só mostra o nível alto.

---

## Árvore de Arquivos Detalhada

```
propostaflow/
├── pyproject.toml              # uv, deps, config de ruff/mypy/pytest
├── uv.lock
├── propostaflow.spec           # PyInstaller (Marco 6)
├── src/propostaflow/
│   ├── principal.py            # entry point: monta dependências e abre a UI
│   ├── config/
│   │   ├── settings.py         # pydantic-settings (.env + defaults)
│   │   ├── paths.py            # diretório de dados por SO
│   │   ├── keyring_store.py    # leitura/escrita de segredos no keyring
│   │   └── logging.py          # logging estruturado
│   ├── core/
│   │   ├── entidades.py        # dataclasses de domínio (não são as tabelas)
│   │   ├── enums.py            # StatusProposta, etc.
│   │   ├── erros.py            # exceções de domínio
│   │   ├── portas.py           # Protocol: Repositorio, FonteEmail, ServicoIA
│   │   └── casos_uso/
│   │       ├── clientes.py         # CRUD de cliente
│   │       ├── propostas.py        # CRUD + máquina de estados (RN-02)
│   │       ├── sincronizar_email.py# orquestra ingestão + dedup (RN-05)
│   │       ├── resumir_thread.py   # chama ServicoIA e persiste Resumo
│   │       └── followups.py        # extração/aplicação de ações
│   ├── agents/
│   │   ├── provedor.py         # ÚNICO módulo que importa openai-agents
│   │   ├── orquestrador.py     # Runner, MAX_TURNOS, evento stream → domínio
│   │   ├── contexto.py         # RunContextWrapper / fatos incrementais
│   │   ├── memoria.py          # janela deslizante + compactação (teto chars)
│   │   └── tools/
│   │       ├── buscar_cliente.py
│   │       ├── salvar_resumo.py     # validação de output num ponto único
│   │       ├── extrair_prazo.py
│   │       └── atualizar_status.py  # sugere, não aplica (RN-04)
│   ├── integrations/
│   │   ├── email/
│   │   │   ├── imap.py         # implementa FonteEmail
│   │   │   └── parser.py       # normaliza MIME → texto plano
│   │   └── llm/
│   │       └── cliente.py      # wrappers de base_url/multi-provedor (ADR-13)
│   ├── data/
│   │   ├── database.py         # engine/session SQLite, run migrations
│   │   ├── modelos.py          # tabelas SQLModel (ver propostaflow-data-model.md)
│   │   └── repositorios/
│   │       ├── cliente_repo.py
│   │       ├── proposta_repo.py
│   │       ├── thread_repo.py
│   │       ├── mensagem_repo.py
│   │       ├── resumo_repo.py
│   │       ├── followup_repo.py
│   │       └── config_repo.py
│   └── ui/
│       ├── app.py              # janela principal + NavigationRail
│       ├── theme.py            # Material 3, cores de status/prazo
│       ├── componentes/        # tabelas, cards de proposta, banner de IA
│       └── views/
│           ├── onboarding.py
│           ├── propostas.py
│           ├── clientes.py
│           ├── threads.py
│           ├── followups.py
│           └── config.py
└── tests/
    ├── unit/                   # core puro (sem rede/DB/Flet)
    ├── integration/            # SQLite real, fakes de IMAP/LLM
    └── e2e/                    # fluxos Flet críticos
```

---

## Protocolos/Interfaces

Só as **três fronteiras reais de variação** são `Protocol` (ISP): trocar de banco,
de provedor de e-mail ou de LLM não deve tocar o `core`.

```python
from typing import Protocol


class RepositorioCliente(Protocol):
    def salvar(self, cliente: Cliente) -> Cliente: ...
    def obter(self, cliente_id: int) -> Cliente | None: ...
    def listar(self, filtro: str | None = None) -> list[Cliente]: ...
    def remover(self, cliente_id: int) -> None: ...


class FonteEmail(Protocol):
    def conectar(self) -> None: ...                       # levanta ErroConexaoEmail
    def listar_mensagens(self, pastas: list[str]) -> list[EmailBruto]: ...
    def desconectar(self) -> None: ...


class ServicoIA(Protocol):
    def triar_mensagem(self, mensagem: EmailBruto) -> Triagem: ...
    def resumir_thread(self, thread: ThreadConteudo) -> ResumoIA: ...
    def extrair_acoes(self, thread: ThreadConteudo) -> list[AcaoExtraida]: ...
```

> `EmailBruto`, `Triagem`, `ThreadConteudo`, `ResumoIA`, `AcaoExtraida` são DTOs
> do `core` — nenhum tipo do `openai-agents` nem do `imapclient` cruza essa
> fronteira (isso é o que mantém `agents` substituível e os testes determinísticos).

---

## Classes e Hierarquia

```
ErroDominio (Exception)
├── ErroValidacao          # entrada inválida de caso de uso
├── ErroTransicaoStatus    # RN-02 violada
├── ErroConexaoEmail       # falha IMAP (caso de borda)
├── ErroIA                 # falha de provedor/budget (RN-08)
└── ErroBudgetExcedido(ErroIA)   # MAX_TURNOS/TOKEN_MAXIMO

AplicacaoServico (base — só injeta dependências comuns)
├── ServicoClientes        # CRUD cliente
├── ServicoPropostas       # CRUD + máquina de estados
├── ServicoSincronizacao   # ingestão IMAP + dedup + associação
├── ServicoResumo          # resumir_thread via ServicoIA
└── ServicoFollowUps       # extrair/aplicar ações

OrquestradorIA              # encapsula Runner, budget, eventos, memória
ProvedorOpenAI              # implementa ServicoIA usando openai-agents (ADR-12)
ClienteImap                 # implementa FonteEmail (ADR-15)
MemoriaThread               # janela deslizante + compactação determinística
```

`ProvedorOpenAI` é a **única** classe do sistema que importa `openai_agents`; o
resto consome `ServicoIA`. Um `ProvedorFake` implementa o mesmo `Protocol` nos
testes (nenhum teste de CI toca rede).

---

## Métodos Centrais

| Classe.método | Assinatura | Contrato |
|---|---|---|
| `ServicoPropostas.criar` | `(titulo, cliente_id, valor, moeda) -> Proposta` | Rejeita `cliente_id` inexistente (RN-01); status inicial `RASCUNHO` |
| `ServicoPropostas.transicionar_status` | `(proposta_id, novo: StatusProposta) -> Proposta` | Só permite transições válidas de RN-02; senão `ErroTransicaoStatus` |
| `ServicoPropostas.transicionar_status` | — | Abrir (reversa) exige flag `explicito=True` (RN-02) |
| `ServicoSincronizacao.sincronizar` | `(pastas: list[str]) -> ResultadoSync` | Idempotente por `message_id` (RN-05); devolve `{novas, ignoradas, erros}`; erro de conexão → `ErroConexaoEmail` e nada é gravado |
| `ServicoSincronizacao._associar_cliente` | `(mensagem) -> int | None` | Casa por e-mail do remetente; sem match → `None` ("Não atribuídas") |
| `ServicoResumo.resumir` | `(thread_id: int) -> Resumo` | Thread sem mensagens → `ErroValidacao` (RN-03); estoura budget → `ErroBudgetExcedido` (RN-08) e **não persiste** resumo parcial |
| `OrquestradorIA.executar` | `(tarefa, contexto) -> ResultadoIA` | Checa `MAX_TURNOS`/`TOKEN_MAXIMO_TOTAL` a cada turno (ADR-16); traduz `stream_run` em eventos (ADR-18); tools não publicam |
| `MemoriaThread.compactar` | `(mensagens) -> str` | Teto de caracteres; truncamento determinístico; marca `truncado=True` (caso de borda thread longa) |
| `ServicoFollowUps.extrair` | `(thread_id) -> list[AcaoFollowUp]` | Ações entram com `confirmada=False` (RN-04); prazo em UTC |
| `ServicoFollowUps.listar_pendentes` | `(filtro_cliente: int | None) -> list[AcaoFollowUp]` | Ordena por `prazo`; vencido = `prazo < agora_utc` |
| `ClienteImap.listar_mensagens` | `(pastas) -> list[EmailBruto]` | Normaliza MIME para texto plano; nunca devolve HTML cru |
| `ProvedorOpenAI.resumir_thread` | `(thread: ThreadConteudo) -> ResumoIA` | Validação de output no ponto único (`salvar_resumo`); conteúdo de e-mail tratado como dado (ADR-17) |

---

## Design Patterns Aplicados

| Pattern | Onde | Por quê |
|---|---|---|
| **Repository** | `data/repositorios/*` | Isola SQL/SQLite do `core`; permite testar casos de uso com repositórios em memória |
| **Adapter** | `integrations/email/imap.py`, `agents/provedor.py` | Traduz IMAP e SDK de IA para as portas do domínio; é o que permite trocar provedor sem tocar `core` |
| **Strategy (via Protocol)** | `ServicoIA`, `FonteEmail` | Escolhe provedor/implementação em runtime; multi-provedor de LLM (ADR-13) |
| **Facade/Orchestrator** | `agents/orquestrador.py` | Único ponto que fala com o Runner, aplica budget, observa stream (ADR-12/16/18) |
| **Value Object** | `core/entidades.py` (dataclasses imutáveis) | Regras de negócio sobre dados imutáveis, sem dependência de ORM |
| **Dependency Injection (construtor)** | `principal.py` monta tudo | `core` não conhece implementações; testável e sem service locator global |

---

## Ordem de Implementação

### Etapa 1 — Esqueleto + config + UI shell
**Arquivos:** `principal.py`, `config/{settings,paths,keyring_store,logging}.py`, `ui/app.py`, `ui/theme.py`
**Depende de:** nenhuma
**Fecha:** Marco 1

### Etapa 2 — Núcleo comercial (clientes/propostas)
**Arquivos:** `core/entidades.py`, `core/enums.py`, `core/erros.py`, `core/portas.py`, `core/casos_uso/{clientes,propostas}.py`, `data/repositorios/{cliente,proposta}_repo.py`, `ui/views/{clientes,propostas}.py`
**Depende de:** Etapa 1 (+ Etapa 2 do data-model para repositórios)
**Fecha:** Marco 2

### Etapa 3 — E-mail e threads
**Arquivos:** `integrations/email/{imap,parser}.py`, `core/casos_uso/sincronizar_email.py`, `data/repositorios/{thread,mensagem}_repo.py`, `ui/views/{threads,nao_atribuidas}.py`
**Depende de:** Etapa 2 (+ Etapa 3 do data-model)
**Fecha:** Marco 3

### Etapa 4 — Agentes de IA
**Arquivos:** `agents/provedor.py`, `agents/orquestrador.py`, `agents/contexto.py`, `agents/memoria.py`, `agents/tools/*`, `integrations/llm/cliente.py`, `core/casos_uso/resumir_thread.py`, `core/portas.py` (ServicoIA), `data/repositorios/resumo_repo.py`
**Depende de:** Etapa 3
**Fecha:** Marco 4

### Etapa 5 — Follow-ups
**Arquivos:** `core/casos_uso/followups.py`, `data/repositorios/followup_repo.py`, `ui/views/followups.py`, `agents/tools/{extrair_prazo,atualizar_status}.py`
**Depende de:** Etapa 4 (+ Etapa 4 do data-model)
**Fecha:** Marco 5

### Etapa 6 — Empacotamento e onboarding
**Arquivos:** `propostaflow.spec`, `ui/views/onboarding.py`, `config/updater.py`, `tests/e2e/*`
**Depende de:** Etapas 1-5
**Fecha:** Marco 6
