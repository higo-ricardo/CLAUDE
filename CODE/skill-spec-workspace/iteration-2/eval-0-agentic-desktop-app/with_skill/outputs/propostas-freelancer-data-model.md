# Modelagem de Dados — Propostas Freelancer

Banco relacional **SQLite** (ADR-13), acessado via SQLAlchemy 2.0 /
SQLModel. Arquivo único em `%APPDATA%\Propostas\propostas.db`
(Windows) / `~/.local/share/propostas/propostas.db` (Linux/macOS). Segredos
**não** moram aqui (ADR-5: keyring). Normalização 3NF no núcleo relacional;
única desnormalização deliberada é a trilha de execução agêntica em JSON
(`ExecucaoAgente.trilha_json`), porque é log e não é consultada por
relatório.

---

## Entidades/Schemas

```python
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr


class StatusProposta(str, Enum):
    RASCUNHO = "rascunho"
    ENVIADA = "enviada"
    EM_NEGOCIACAO = "em_negociacao"
    GANHA = "ganha"
    PERDIDA = "perdida"


class StatusResumo(str, Enum):
    VALIDO = "valido"            # resumo utilizável, editável
    SEM_CONTEUDO = "sem_conteudo"  # thread vazia; nenhum token gasto
    INCOMPLETO = "incompleto"    # falha de streaming / provedor caiu
    ORCAMENTO_EXCEDIDO = "orcamento_excedido"
    CANCELADO = "cancelado"


class Cliente(BaseModel):
    id: int | None = None
    nome: str
    emails: list[str] = []       # domínios/e-mails usados para vincular thread (RF-03)
    contato: str | None = None
    criado_em: datetime


class Proposta(BaseModel):
    id: int | None = None
    cliente_id: int              # FK; cliente excluído => propostas removidas em cascata
    titulo: str
    valor_centavos: int | None = None   # dinheiro em inteiro (centavos); None = não informado
    prazo: datetime | None = None
    status: StatusProposta = StatusProposta.RASCUNHO
    atualizado_em: datetime


class Thread(BaseModel):
    id: int | None = None
    cliente_id: int | None = None   # NULL => "Não atribuída" (RN-01)
    assunto: str
    raiz_message_id: str | None = None
    ultima_mensagem_em: datetime | None = None
    parcial: bool = False           # True quando a importação IMAP foi interrompida


class Mensagem(BaseModel):
    id: int | None = None
    thread_id: int
    message_id: str                 # UNIQUE por thread => dedup de reimportação
    remetente: str
    para: list[str] = []
    enviada_em: datetime
    corpo_texto: str                # HTML já sanitizado (ADR-17)
    conteudo_suspeito: bool = False # flag de possível prompt injection


class Resumo(BaseModel):
    id: int | None = None
    thread_id: int
    status: StatusResumo
    texto: str                      # resumo em linguagem natural (exibido)
    # campos extraídos com ORIGEM obrigatória (RF-06); None quando sem evidência
    valor_centavos: int | None = None
    prazo: datetime | None = None
    status_proposta_sugerido: StatusProposta | None = None
    evidencias_json: str = "[]"     # [{"campo": "valor", "message_id": "..."}]
    tokens_gastos: int = 0
    criado_em: datetime


class FatoThread(BaseModel):
    id: int | None = None
    execucao_id: int
    chave: str                      # ex.: "prazo_negociado", "desconto_pedido"
    valor: str                      # persistido no contexto da execução (ADR-18)
    message_id_origem: str | None = None


class ExecucaoAgente(BaseModel):
    id: int | None = None
    thread_id: int
    agente_final: str | None = None        # ex.: "redator" (RF-14)
    turnos: int = 0
    tokens_total: int = 0
    status: StatusResumo
    trilha_json: str = "[]"                # log de itens de stream (ADR-15); não é dado de relatório
    iniciado_em: datetime
    concluido_em: datetime | None = None


class ContaEmail(BaseModel):
    id: int | None = None
    provedor: str                   # ex.: "imap.gmail.com"
    porta: int = 993
    usuario: str
    # SENHA NÃO FICA AQUI: referência ao keyring (ADR-5 / RN-07)
    ativa: bool = True


class Configuracao(BaseModel):
    chave: str                      # PK lógica: "modelo_ia", "provedor_ia", "max_turnos"
    valor: str                      # serializado; limites e preferências (RF-12)
```

---

## Relações

| Entidade A | Relação | Entidade B | Regra |
|---|---|---|---|
| `Cliente` | 1:N | `Proposta` | `ON DELETE CASCADE`; proposta não existe sem cliente |
| `Cliente` | 1:N | `Thread` | **`ON DELETE SET NULL`** — excluir cliente devolve threads a "Não atribuída" (RN-01); nunca apaga thread/mensagem |
| `Thread` | 1:N | `Mensagem` | `ON DELETE CASCADE`; `UNIQUE(thread_id, message_id)` (dedup) |
| `Thread` | 1:N | `Resumo` | Mantém histórico; apenas 1 com `status=VALIDO` é "o atual" por thread (RN-08), escolhido por `criado_em` |
| `Thread` | 1:N | `ExecucaoAgente` | Log de auditoria; `ON DELETE CASCADE` com a thread |
| `ExecucaoAgente` | 1:N | `FatoThread` | Fatos do contexto daquela execução (ADR-18) |
| `ContaEmail` | 1:N | `ContaEmail` (nenhuma) | Tabela independente; a conta `ativa` é a fonte da sincronização |
| `Configuracao` | — | — | Chave-valor; sem FK |

---

## Migrations

Ferramenta: **Alembic** com `env.py` apontando para os modelos SQLModel
(`target_metadata`), revisões versionadas em `infra/migrations/versions/`.
Convenções:

- Uma revisão por etapa de implementação deste plano; nunca editar revisão
  já aplicada em produção — corrigir com nova revisão.
- `render_as_batch=True` no SQLite (o ALTER TABLE nativo é limitado;
  batch recria a tabela preservando dados).
- Toda migração que adiciona coluna `NOT NULL` traz `server_default`.
- Gotcha SQLite: `PRAGMA foreign_keys=ON` precisa ser emitido **por
  conexão** (evento do engine), senão as regras `CASCADE`/`SET NULL` acima
  não disparam.

---

## Ordem de Implementação

### Etapa 1 — Núcleo comercial
**Arquivos:** `infra/db.py`, `infra/repositorios.py` (RepositorioClientes,
RepositorioPropostas), migração `0001_nucleo`.
**Depende de:** nada.
**Cobre:** `Cliente`, `Proposta`, `Configuracao`.

### Etapa 2 — Ingestão de e-mail
**Arquivos:** migração `0002_email`; RepositorioThreads,
RepositorioMensagens, RepositorioContas.
**Depende de:** Etapa 1.
**Cobre:** `Thread`, `Mensagem`, `ContaEmail`; índice único
`(thread_id, message_id)` e índice em `Thread.raiz_message_id`.

### Etapa 3 — Resumos e execuções agênticas
**Arquivos:** migração `0003_execucoes`; RepositorioResumos,
RepositorioExecucoes, RepositorioFatos.
**Depende de:** Etapa 2.
**Cobre:** `Resumo`, `ExecucaoAgente`, `FatoThread`.

### Etapa 4 — Configurações e preferências
**Arquivos:** migração `0004_config` (índice/populate de `Configuracao`).
**Depende de:** Etapa 1.
**Cobre:** valores iniciais `modelo_ia`, `provedor_ia`, `max_turnos=12`,
`token_maximo_total`, `tema`.
