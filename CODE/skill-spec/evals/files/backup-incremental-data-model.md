# Modelagem de Dados — Backup Incremental

## Entidades/Schemas

```python
class ArquivoIndexado(BaseModel):
    caminho: str
    mtime: float
    tamanho_bytes: int   # já armazenado: usado para detectar mudança de conteúdo
```

## Relações

| Entidade A | Relação | Entidade B | Regra |
|---|---|---|---|
| `Backup` | 1:N | `ArquivoIndexado` | cascade ao apagar o backup |

## Migrations

Alembic; schema versionado em `alembic/versions/`.

## Ordem de Implementação

### Etapa 1 — Tabela de índice
**Arquivos:** `alembic/versions/0001_indice.py`
**Depende de:** nada
