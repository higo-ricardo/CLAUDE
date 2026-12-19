# Modelagem de Código — Backup Incremental

## Árvore de Arquivos Detalhada

```
backup/
├── main.py            # entry point da CLI
├── cli/
│   └── comandos.py    # parsing de argumentos e despacho
├── scanner/
│   └── scan.py        # varre a origem, compara com o índice
├── copier/
│   └── copy.py        # copia arquivos novos/alterados
└── testes/
    └── test_backup.py
```

## Protocolos/Interfaces

```python
class OrigemDeArquivos(Protocol):
    def listar(self) -> Iterable[Arquivo]: ...
```

## Classes e Hierarquia

```
LimiteDeBackup
└── LimitePorEspaco   # regra atual: soma o tamanho_bytes do plano
```

## Métodos Centrais

| Classe.método | Assinatura | Contrato |
|---|---|---|
| `LimiteDeBackup.excedido` | `(bytes_usados: int) -> bool` | True quando a soma de `tamanho_bytes` do plano ultrapassa o teto (50 GiB); a cópia não inicia |
| `Scanner.listar` | `() -> Iterable[Arquivo]` | Devolve cada arquivo com `caminho`, `mtime` e `tamanho_bytes` (já fornece o insumo da soma do limite) |
| `Copier.copiar` | `(plano: Plano) -> Resumo` | Copia o plano e agrega contadores de copiados/ignorados/erros |

## Ordem de Implementação

### Etapa 1 — Scanner + índice
**Arquivos:** `backup/scanner/scan.py`
**Depende de:** nada

### Etapa 2 — Limite e cópia
**Arquivos:** `backup/copier/copy.py`
**Depende de:** Etapa 1
