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

| Regra | Descrição | Critério de aceite |
|---|---|---|
| **RN-01** | Um backup copia no máximo **100 GB** de dados por execução — o limite é de **espaço usado** (soma dos tamanhos dos arquivos a copiar), **não** de número de arquivos. Acima disso, aborta e pede para o usuário subdividir a origem. | Origem com total a copiar de 120 GB: a execução aborta com exit code dedicado e mensagem sugerindo subdivisão, **sem copiar nenhum arquivo**. |
| **RN-02** | O limite é medido pela soma dos tamanhos lógicos dos arquivos a copiar, verificado **antes** de iniciar qualquer escrita no destino (não pelo espaço livre do destino). | Com total a copiar ≤ 100 GB, nenhuma mensagem de limite é emitida e a cópia prossegue; com total > 100 GB, nenhuma escrita no destino ocorre antes do aborto. |

> **Inferido (não informado pelo cliente)** — confirmar antes de congelar a spec: (a) o valor de 100 GB, (b) que "espaço usado" é a soma dos tamanhos dos arquivos a copiar na execução (e não o espaço total já ocupado no destino nem o espaço livre restante), (c) que o limite é inclusivo (≤ 100 GB passa).

### Casos de Borda

| Cenário | Comportamento esperado |
|---|---|
| Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
| Total a copiar exatamente igual ao limite (100 GB) | Prossegue normalmente — o limite é inclusivo (≤ 100 GB) |
| Um único arquivo maior que o limite total | Aborta como na RN-01, aponta o arquivo responsável e não o copia parcialmente |
| Espaço livre do destino acaba durante a cópia | A cópia para, o arquivo corrente vai para "erros" e o resumo indica espaço insuficiente; o índice permanece consistente |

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
- Total a copiar acima do limite aborta sem copiar arquivos (RN-01)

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
