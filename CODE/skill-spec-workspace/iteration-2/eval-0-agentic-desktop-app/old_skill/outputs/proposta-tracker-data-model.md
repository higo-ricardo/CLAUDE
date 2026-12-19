# Modelagem de Dados — Proposta Tracker

**Banco:** um único arquivo **SQLite** por usuário, em
`%APPDATA%/PropostaTracker/proposta_tracker.db` (Windows) e equivalente
`~/.local/share/PropostaTracker/` / `~/Library/Application Support/` nos
demais SOs (NFR dados locais). Modelos declarados com **SQLModel** (SQLAlchemy
+ Pydantic, ADR-18). Normalização pragmática: entidades de domínio separadas,
mas sem separar em tabelas o que é sempre lido junto (ex.: pontos-chave do
resumo ficam como JSON na própria `resumo_thread`).

**Migrações:** runner próprio versionado por `PRAGMA user_version`, com
scripts SQL ordenados em `infra/migracoes/` (ADR-30). Ferramenta de migração
externa (Alembic) deliberadamente não usada para não complicar o
empacotamento PyInstaller.

**Regras transversais:**

- Datas sempre em **UTC ISO-8601** no banco; conversão para o fuso local só na UI.
- `id` de todas as entidades é `int` autoincremento (simples e local); o
  `Message-ID` do e-mail é chave natural **única** de `mensagem`.
- Hornos de auditoria imutáveis: `historico_status` e `evento_agente` nunca
  são atualizados depois de inseridos.
- Segredos **não** entram em nenhuma tabela — vão para o keyring (ADR-03,
  RN-09).

---

## Entidades/Schemas

```python
from datetime import datetime
from enum import Enum
from sqlmodel import Field, SQLModel, JSON, Column, UniqueConstraint


class StatusProposta(str, Enum):
    nova = "nova"
    em_negociacao = "em_negociacao"
    aguardando_cliente = "aguardando_cliente"
    aceita = "aceita"
    recusada = "recusada"
    arquivada = "arquivada"


class Origem(str, Enum):
    ia = "ia"
    humano = "humano"


# --- Clientes e propostas -------------------------------------------------

class Cliente(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    nome: str
    dominio_email: str | None = None      # ex.: "empresa.com"; usado no vínculo automático
    email_principal: str | None = None    # desempata domínio compartilhado (caso de borda)
    notas: str = ""
    criado_em: datetime
    atualizado_em: datetime


class Proposta(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    cliente_id: int = Field(foreign_key="cliente.id", index=True)
    titulo: str
    valor_estimado: float | None = None
    moeda: str = "BRL"
    status: StatusProposta = StatusProposta.nova
    origem_status: Origem = Origem.ia        # precedência: humano > ia (RN-05)
    confianca_ia: float | None = None        # [0,1]; < 0.6 exibe "revisar" (RN-07)
    origem_vinculo: Origem = Origem.ia       # se humano, IA não sobrescreve (RN-05/RN-08)
    proxima_acao: str = ""
    ultima_atividade_em: datetime            # base do "parada" em 14 dias (RN-11)
    criado_em: datetime
    atualizado_em: datetime


class HistoricoStatus(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    proposta_id: int = Field(foreign_key="proposta.id", index=True)
    status_anterior: StatusProposta | None = None
    status_novo: StatusProposta
    origem: Origem
    motivo: str = ""
    execucao_agente_id: int | None = Field(default=None, foreign_key="execucao_agente.id")
    em: datetime                              # append-only (RN-06)


# --- Threads e mensagens --------------------------------------------------

class Thread(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    cliente_id: int | None = Field(default=None, foreign_key="cliente.id", index=True)
    proposta_id: int | None = Field(default=None, foreign_key="proposta.id", index=True)
    origem_vinculo: Origem = Origem.ia        # manual prevalece (RN-05)
    comercial: bool | None = None             # preenchido pela Triagem (RN-04)
    vinculo_ambiguo: bool = False             # dois clientes, mesmo domínio (caso de borda)
    assunto: str
    hash_conversa: str = Field(sa_column=Column(UniqueConstraint("uq_thread_hash")))
    participantes: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    primeira_mensagem_em: datetime
    ultima_mensagem_em: datetime
    qtd_mensagens: int = 0


class Mensagem(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="thread.id", index=True)
    message_id: str = Field(index=True, unique=True)   # idempotência do sync (RN-03)
    id_sintetico: bool = False                # true quando o cabeçalho faltava
    remetente: str
    destinatarios: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    data: datetime
    assunto: str
    corpo_texto: str                          # já extraído de HTML quando aplicável
    corpo_truncado: bool = False
    tem_anexo: bool = False
    sincronizado_em: datetime


# --- Saídas da IA ---------------------------------------------------------

class ResumoThread(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="thread.id", index=True)
    versao: int                               # histórico versionado (RN-08)
    resumo: str                               # <= 500 chars (RF-06)
    pontos_chave: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    proxima_acao: str
    status_sugerido: StatusProposta | None = None
    confianca: float | None = None
    baseado_em_n: int                         # quantas mensagens entraram (ADR-27)
    janela_truncada: bool = False
    modelo: str
    tokens_entrada: int = 0
    tokens_saida: int = 0
    execucao_agente_id: int | None = Field(default=None, foreign_key="execucao_agente.id")
    ativo: bool = True                        # só a versão ativa aparece no detalhe
    gerado_em: datetime


# --- Execução agêntica (observabilidade) ---------------------------------

class ExecucaoAgente(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    iniciado_em: datetime
    finalizado_em: datetime | None = None
    agente_final: str | None = None           # result.last_agent (ADR-23)
    turnos: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    custo_estimado: float = 0.0
    status: str = "em_andamento"              # em_andamento|ok|orcamento_excedido|rate_limit|erro
    erro: str | None = None
    thread_id: int | None = Field(default=None, foreign_key="thread.id")


class EventoAgente(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    execucao_id: int = Field(foreign_key="execucao_agente.id", index=True)
    tipo: str                                 # turno|tool_call|tool_result|handoff|validacao|fim
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON))
    em: datetime                              # append-only (ADR-22)


# --- Infra local ----------------------------------------------------------

class Sincronizacao(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    iniciado_em: datetime
    finalizado_em: datetime | None = None
    janela_dias: int
    mensagens_novas: int = 0
    mensagens_atualizadas: int = 0
    status: str = "em_andamento"              # em_andamento|ok|erro|interrompida
    erro: str | None = None


class Configuracao(SQLModel, table=True):
    chave: str = Field(primary_key=True)      # ex.: "tema", "janela_sync_dias", "modelo_ia"
    valor: str                                # serializado como string JSON
    atualizado_em: datetime
```

---

## Relações

| Entidade A | Relação | Entidade B | Regra |
|---|---|---|---|
| `Cliente` | 1:N | `Thread` | `thread.cliente_id` nulo até o vínculo; `ON DELETE SET NULL` (apagar cliente não apaga e-mail) |
| `Cliente` | 1:N | `Proposta` | Obrigatório; `ON DELETE CASCADE` (apagar cliente remove suas propostas) |
| `Thread` | 1:N | `Mensagem` | Obrigatório; `ON DELETE CASCADE`; unicidade de `mensagem.message_id` |
| `Thread` | N:1 | `Proposta` | Opcional (`proposta_id` nulo); uma thread pertence a no máximo uma proposta (RN-01) |
| `Proposta` | 1:N | `HistoricoStatus` | `ON DELETE CASCADE`; append-only, nunca atualizado (RN-06) |
| `Thread` | 1:N | `ResumoThread` | Versionado; no máximo uma linha com `ativo=True` por thread (RN-08) |
| `ExecucaoAgente` | 1:N | `EventoAgente` | `ON DELETE CASCADE`; append-only (ADR-22) |
| `ExecucaoAgente` | 1:N | `ResumoThread` / `HistoricoStatus` | Referência opcional para rastrear qual execução produziu a saída |
| `Configuracao` | — | — | Chave-valor; nunca contém segredo (RN-09) |

Índices obrigatórios: `mensagem.message_id` (UNIQUE), `thread.cliente_id`,
`proposta.cliente_id`, `proposta.status`, `historico_status.proposta_id`,
`evento_agente.execucao_id`. Índice de busca textual (`FTS5`) sobre
`cliente.nome`, `thread.assunto` e `resumo_thread.resumo` para atender RF-12
sem varredura completa.

---

## Migrations

Estratégia (ADR-30): o app, no boot, lê `PRAGMA user_version`, compara com a
versão-alvo do código e aplica, **em uma transação por arquivo**, os scripts
pendentes em ordem numérica. Se um script falha, faz rollback e o app sobe em
modo degradado com mensagem (caso de borda "banco corrompido").

Convenção de nome: `NNN_descricao.sql`, com `NNN` = `user_version` resultante.

| Versão | Arquivo | Conteúdo |
|---|---|---|
| 1 | `001_inicial.sql` | `configuracao`, tabela de controle e índice-base |
| 2 | `002_threads.sql` | `cliente`, `thread`, `mensagem` + índices/unicidade |
| 3 | `003_propostas.sql` | `proposta`, `historico_status`, `execucao_agente`, `evento_agente` |
| 4 | `004_notas_busca.sql` | índice FTS5 de busca; ajustes de coluna em `proposta` |

Regra: **nunca** editar um script já publicado; correção vira script novo com
versão maior. Backup automático do arquivo `.db` antes de aplicar a migração
de esquema (cópia `*.pre-vN.bak` na pasta de dados).

---

## Ordem de Implementação

### Etapa 1 — Base de configuração e controle de migração

**Arquivos:** `infra/db.py`, `infra/migracoes/001_inicial.sql`, modelos
`Configuracao`.
**Depende de:** nenhuma.

### Etapa 2 — Clientes, threads e mensagens

**Arquivos:** `infra/migracoes/002_threads.sql`, modelos `Cliente`, `Thread`,
`Mensagem`, `infra/repositorios/{clientes,threads,mensagens}.py`.
**Depende de:** Etapa 1.

### Etapa 3 — Saídas da IA e observabilidade

**Arquivos:** `infra/migracoes/003_propostas.sql`, modelos `Proposta`,
`HistoricoStatus`, `ResumoThread`, `ExecucaoAgente`, `EventoAgente`,
`infra/repositorios/{propostas,historico_status,execucoes_agente,resumos}.py`.
**Depende de:** Etapa 2 (FKs para `thread`/`cliente`).

### Etapa 4 — Busca e notas

**Arquivos:** `infra/migracoes/004_notas_busca.sql`, serviços de índice FTS5
em `infra/repositorios/busca.py`.
**Depende de:** Etapa 3.

### Etapa 5 — Exportação

**Arquivos:** `infra/exportadores/{csv,markdown}.py`; sem novo schema.
**Depende de:** Etapa 3.
