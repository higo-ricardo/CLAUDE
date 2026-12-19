# Modelagem de Dados — PropostaFlow

Banco **SQLite** (arquivo único `propostaflow.db` no diretório de dados do
usuário), acessado via **SQLModel** (Pydantic + SQLAlchemy), com migrations
gerenciadas por **Alembic**. Normalização moderada: entidades transacionais em
3NF; campos de resumo e payloads de IA são guardados como texto/JSON de propósito
(o histórico de resumo é imutável e não precisa de query relacional fina).

Todas as datas são armazenadas em **UTC** (`datetime` com `tzinfo=UTC`); a UI
converte para o fuso local. Chaves primárias inteiras auto-incrementais; chaves
naturais externas (ex.: `Message-ID` de e-mail) recebem índice único.

---

## Entidades/Schemas

```python
from datetime import datetime
from enum import Enum
from sqlmodel import SQLModel, Field, Relationship


class StatusProposta(str, Enum):
    RASCUNHO = "rascunho"
    ENVIADA = "enviada"
    EM_NEGOCIACAO = "em_negociacao"
    ACEITA = "aceita"
    RECUSADA = "recusada"


class Cliente(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    nome: str = Field(index=True)
    email_principal: str | None = Field(default=None, index=True)
    notas: str | None = None
    criado_em: datetime
    atualizado_em: datetime


class Proposta(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    titulo: str = Field(index=True)
    valor: float | None = None
    moeda: str = Field(default="BRL", max_length=3)   # RN/caso de borda: nunca somar moedas distintas
    status: StatusProposta = Field(default=StatusProposta.RASCUNHO, index=True)
    enviada_em: datetime | None = None
    prazo_validade: datetime | None = None
    cliente_id: int = Field(foreign_key="cliente.id", index=True)  # RN-01: obrigatório
    criado_em: datetime
    atualizado_em: datetime


class ThreadEmail(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    assunto: str | None = None
    cliente_id: int | None = Field(default=None, foreign_key="cliente.id", index=True)  # None = "Não atribuídas"
    proposta_id: int | None = Field(default=None, foreign_key="proposta.id")
    primeira_mensagem_em: datetime | None = None
    ultima_mensagem_em: datetime | None = None
    qtd_mensagens: int = 0              # desnormalizado para listagem rápida
    criado_em: datetime


class Mensagem(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    message_id: str = Field(index=True, unique=True)   # RN-05: dedup por Message-ID
    thread_id: int = Field(foreign_key="threademail.id", index=True)
    remetente: str | None = None
    destinatarios: str | None = None
    enviada_em: datetime | None = None
    corpo_texto: str | None = None      # texto plano, nunca HTML cru
    direcao: str = Field(default="recebida")   # "recebida" | "enviada"
    importada_em: datetime


class Resumo(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="threademail.id", index=True)
    texto: str                          # conteúdo do resumo da IA
    modelo: str                         # RF-13: auditoria — modelo usado
    gerado_em: datetime                 # RF-13: auditoria — quando
    turnos_usados: int | None = None    # ADR-16: orçamento observado
    tokens_usados: int | None = None
    truncado: bool = False              # caso de borda: thread longa compactada


class AcaoFollowUp(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    thread_id: int | None = Field(default=None, foreign_key="threademail.id")
    proposta_id: int | None = Field(default=None, foreign_key="proposta.id")
    descricao: str
    prazo: datetime | None = None       # em UTC (caso de borda de fuso)
    status: str = Field(default="pendente")   # "pendente" | "concluida" | "descartada"
    origem: str = Field(default="ia")   # "ia" | "manual"
    confirmada: bool = False            # RN-04: só entra na lista ativa após confirmação
    criado_em: datetime


class Configuracao(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    chave: str = Field(index=True, unique=True)
    valor: str                          # JSON serializado; segredos NÃO ficam aqui (vão no keyring)
    atualizado_em: datetime
```

> **Sobre segredos:** senha IMAP e API key do LLM **não** têm coluna aqui — ficam
> no keyring do SO (ADR-4). `Configuracao` guarda só preferências não sensíveis
> (pastas IMAP selecionadas, host/porta/usuário, tema, IA habilitada).

---

## Relações

| Entidade A | Relação | Entidade B | Regra |
|---|---|---|---|
| `Cliente` | 1:N | `Proposta` | Obrigatório (RN-01); `ON DELETE RESTRICT` — não apagar cliente com propostas sem confirmação |
| `Cliente` | 1:N | `ThreadEmail` | Opcional; `SET NULL` ao apagar cliente (thread vai para "Não atribuídas") |
| `ThreadEmail` | 1:N | `Mensagem` | `CASCADE` — apagar thread apaga mensagens; unicidade em `Mensagem.message_id` |
| `ThreadEmail` | 1:N | `Resumo` | `CASCADE`; múltiplos resumos por thread (histórico + regeneração) |
| `Proposta` | 1:N | `AcaoFollowUp` | Opcional; `SET NULL` |
| `ThreadEmail` | 1:N | `AcaoFollowUp` | Opcional; `SET NULL` |
| `Configuracao` | — | — | Chave-valor; `chave` única |

**Índices:** `Proposta.cliente_id`, `Proposta.status`, `Mensagem.message_id`
(único), `Mensagem.thread_id`, `ThreadEmail.cliente_id`, `Resumo.thread_id`,
`AcaoFollowUp.prazo`, `Configuracao.chave` (único).

---

## Migrations

- Ferramenta: **Alembic** com `autogenerate` a partir dos modelos SQLModel, mas
  revisão sempre revisada à mão antes de commitar (autogenerate não detecta
  rename de coluna nem mudança de enum com segurança).
- **Baseline:** migration `0001_inicial` cria todo o schema acima.
- **Convenção de versão:** `NNNN_descricao_curta`; mudança que quebra schema exige
  migration com passo de dados explícito (não só `ALTER`).
- **Compatibilidade:** o app checa `alembic_version` na abertura e roda
  `upgrade head` antes de servir a UI; se a migration falhar, o app abre em modo
  somente-leitura com aviso (nunca starta com schema desatualizado).
- **Enums:** `StatusProposta` é armazenado como `VARCHAR` (valor string), não
  como `Enum` nativo do SQLite — evita migration dolorosa ao adicionar status.

---

## Ordem de Implementação

### Etapa 1 — Schema base + conexão
**Arquivos:** `src/propostaflow/data/database.py`, `data/modelos.py`, `migrations/0001_inicial.py`
**Depende de:** nenhuma

### Etapa 2 — Repositórios de cliente/proposta
**Arquivos:** `data/repositorios/cliente_repo.py`, `data/repositorios/proposta_repo.py`
**Depende de:** Etapa 1

### Etapa 3 — Repositórios de e-mail/thread
**Arquivos:** `data/repositorios/thread_repo.py`, `data/repositorios/mensagem_repo.py`
**Depende de:** Etapa 1

### Etapa 4 — Repositórios de resumo/follow-up/config
**Arquivos:** `data/repositorios/resumo_repo.py`, `data/repositorios/followup_repo.py`, `data/repositorios/config_repo.py`, `migrations/0002_indices_busca.py`
**Depende de:** Etapas 2 e 3

### Etapa 5 — Repositório de configuração e leitura/escrita no caminho do SO
**Arquivos:** `config/paths.py`, `data/repositorios/config_repo.py`
**Depende de:** Etapa 1
