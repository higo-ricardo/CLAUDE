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

> **Atualização por rastreabilidade (v1.1):** o caso de teste que validava o limite de **5000 arquivos** passa a validar o limite por **espaço usado** (ver RN-01). O arquivo `backup-incremental-test-plan.md` não faz parte deste conjunto de arquivos, então a edição fica registrada como pendência (PA-03) em vez de ser reescrita aqui.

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
| **RN-01** | Um backup processa no máximo **50 GB de espaço usado** (soma dos tamanhos dos arquivos a copiar, isto é, novos + alterados); acima disso, aborta **antes de iniciar a cópia** e pede para o usuário subdividir as pastas de origem |

> **Assunção (a confirmar):** o cliente definiu a *dimensão* do limite (espaço usado, não número de arquivos), mas não informou o *valor*. Adotamos **50 GB** como padrão. Confirmar em PA-01 antes de fechar a regra.
>
> **Nota de implementação:** o cálculo do espaço usado reaproveita os tamanhos já coletados pelo `scanner` durante a detecção de mudanças; não é necessário reescanear o destino.

### Casos de Borda

| Cenário | Comportamento esperado |
|---|---|
| Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
| Espaço usado a copiar ultrapassa o limite (RN-01) | Nada é copiado: o comando aborta com erro claro indicando o total calculado e o limite, e sugere subdividir a origem |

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

---

## 11. Pendências e Perguntas Abertas

| ID | Pergunta / Pendência | Impacto |
|---|---|---|
| **PA-01** | Qual o valor exato do limite de espaço usado? Assumimos **50 GB** em RN-01 | Bloqueia o fechamento de RN-01 |
| **PA-02** | O limite deve ser configurável (ex.: `--max-size`), ou permanece fixo? | Se configurável, entra na CLI (RF-02) e no `--help` |
| **PA-03** | Atualizar `backup-incremental-test-plan.md`: substituir o caso de "5000 arquivos" pelo caso de limite por espaço (RN-01) | Rastreabilidade dos testes |

---

## 12. Histórico de Revisões

| Data | Versão | Mudança | Origem |
|---|---|---|---|
| — | 1.0 | Spec original | — |
| 2026-10-16 | 1.1 | RN-01 muda de "máximo 5000 arquivos" para "máximo 50 GB de espaço usado"; adicionado caso de borda do limite; registrada a propagação para o plano de teste (PA-03) e perguntas abertas | Mudança de regra de negócio solicitada pelo cliente |
