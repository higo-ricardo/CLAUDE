# SPEC — Backup Incremental (Python + Click)

Ferramenta de linha de comando que copia pastas para um HD externo, copiando apenas o que mudou desde o último backup. A peça central é o índice local que evita reescanear tudo a cada execução.

---

## 1. Visão

### Problema

Copiar a pasta inteira a cada backup é lento e desperdiça espaço no HD externo.

### Escopo

- Entra: backup incremental de uma ou mais pastas locais para um destino.
- Fica fora: backup em nuvem, versionamento de arquivo, interface gráfica.

### Usuários

- **Analista de TI**: roda o backup manualmente ou via agendador e confere o resumo.

---

## 2. ADRs (Decisões de Arquitetura por Etapa)

### 2.1 Onboarding

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-1** | Sem onboarding interativo; primeira execução mostra o `--help` | É CLI, o usuário já chega com um comando em mente |

### 2.2 Setup Inicial

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-2** | Empacotar como binário standalone (PyInstaller) | O usuário final não tem Python instalado |

### 2.3 Componentes

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-3** | Separar `scanner`, `copier` e `cli` | Permite testar a cópia sem tocar no parsing de argumentos |

### 2.4 Frontend

Não se aplica, porque é uma CLI sem interface visual.

### 2.5 Backend

| ADR | Decisão | Motivo |
|---|---|---|
| **ADR-4** | Índice de backup em SQLite ao lado do destino | Comparar rápido sem reescanear tudo |

### 2.6 API

Não se aplica, porque não há API de rede.

### 2.7 Configurações de PWA

Não se aplica, porque não é PWA.

### 2.8 Testes

Estratégia: unitário (scanner, copier) + integração (backup ponta a ponta em pasta temporária). Plano detalhado: `backup-incremental-test-plan.md`.

---

## 3. Requisitos Funcionais

| ID | Requisito | Critério de aceite |
|---|---|---|
| **RF-01** | Copiar apenas arquivos novos ou alterados desde o último backup | Segunda execução sem mudanças copia 0 arquivos |
| **RF-02** | Exibir resumo ao final (copiados, ignorados, erros) | Resumo impresso com os três contadores |

---

## 4. Requisitos Não Funcionais

| NFR | Descrição |
|---|---|
| **Saída máquina-legível** | Opção `--json` imprime o resumo como JSON válido |
| **Idempotência de comando** | Rodar duas vezes com o mesmo input não corrompe o índice |

---

## 5. Regras de Negócio e Casos de Borda

### Regras de Negócio

| Regra | Descrição |
|---|---|
| **RN-01** | Um backup processa no máximo 50 GiB de dados — a soma de `tamanho_bytes` dos arquivos do plano; quando essa soma ultrapassa o teto, aborta antes de copiar e pede para o usuário subdividir a origem. *(Regra alterada pelo cliente: o limite passou a ser por **espaço usado** — bytes somados — e não mais por número de arquivos. O cliente fixou a unidade/usar "bytes somados", mas **não** informou o número; o teto de **50 GiB é inferido** do padrão de mercado e fica sujeito a ajuste.)* |

### Casos de Borda

| Cenário | Comportamento esperado |
|---|---|
| Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
| Plano cuja soma de `tamanho_bytes` é exatamente igual ao teto | O backup prossegue: o limite só é excedido quando a soma é **estritamente maior** que o teto (inferido) |

---

## 6. Design e UX

Não se aplica, porque é uma CLI sem interface visual.

---

## 7. Arquitetura

```
backup/
├── scanner/
├── copier/
└── cli/
```

Árvore de arquivos detalhada: ver `backup-incremental-code-model.md`.

| Parte | Depende de | Não deve depender de |
|---|---|---|
| `cli` | `scanner`, `copier` | — |
| `copier` | `scanner` | `cli` |

---

## 8. Modelagem de Código

Paradigma funcional; tipagem exigida (mypy). Plano detalhado: `backup-incremental-code-model.md`.

---

## 9. Modelagem de Dados

Persistência própria (índice SQLite de arquivos já copiados). Plano detalhado: `backup-incremental-data-model.md`.

---

## 10. Estratégia de Entregas por Fases (Milestones)

### Marco 1 — Backup incremental funcional

**O que o usuário vê:**

```bash
backup --src ./docs --dst E:\
# → "Copiados: 42, Ignorados: 0, Erros: 0"
```

**Comando de verificação:**

```bash
pytest tests/test_backup_e2e.py
```

**Critério de aceite:**
- Segunda execução sem mudanças copia 0 arquivos
- Plano cuja soma de `tamanho_bytes` ultrapassa o teto (50 GiB) é abortado antes de qualquer cópia, com o excesso reportado em bytes

**Planos referenciados:** Etapa 1 de `backup-incremental-code-model.md` + `backup-incremental-test-plan.md`

**Arquivos criados:**

```
backup/cli/main.py
backup/scanner/scan.py
backup/copier/copy.py
```

| Marco | O que entrega | Comando de verificação | Dias |
|---|---|---|---|
| 1 | Backup incremental funcional | `pytest tests/test_backup_e2e.py` | 3 |
