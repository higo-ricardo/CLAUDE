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

> **Nota de revisão:** a mudança da RN-01 (limite por espaço, ver §5) propaga por rastreabilidade para os casos de teste de `backup-incremental-test-plan.md`, que precisa ser re-gravado com o caso do limite por espaço. Os planos de código e de dados **não** são re-gravados por essa mudança (ver §8 e §9).

---

## 3. Requisitos Funcionais

| ID | Requisito | Critério de aceite |
|---|---|---|
| **RF-01** | Copiar apenas arquivos novos ou alterados desde o último backup | Segunda execução sem mudanças copia 0 arquivos |
| **RF-02** | Exibir resumo ao final (copiados, ignorados, erros) e o espaço total copiado | Resumo impresso com os três contadores e o total em bytes (formato legível) |

*(O "espaço total copiado" no RF-02 é **inferido**: decorre da RN-01 por espaço para o usuário conferir o quanto do limite foi usado. Remover se o cliente não quiser mudança no resumo.)*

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
| **RN-01** | Um backup processa no máximo **50 GB de dados** — soma do tamanho dos arquivos a copiar, verificada **antes** de iniciar a cópia; acima disso, aborta sem copiar nada e pede para o usuário subdividir a origem |

*(A regra — limite por espaço usado em vez de número de arquivos — é **pedido explícito do cliente**. O valor de **50 GB é inferido**: o cliente mudou a métrica, mas não informou o número. Confirmar o valor com o cliente antes de fechar a spec.)*

### Casos de Borda

| Cenário | Comportamento esperado |
|---|---|
| Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
| Um único arquivo a copiar já é maior que o limite de espaço | Aborta antes de copiar qualquer arquivo e reporta o arquivo e o limite excedido *(inferido, decorrente da RN-01)* |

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

> **Nota de revisão:** esta seção **não** foi re-gravada. A mudança da RN-01 pode alterar o contrato do método que aplica o limite (de contagem de arquivos para soma de bytes) — verificar `backup-incremental-code-model.md`; só re-gravar esse plano se o contrato de método de fato mudar.

---

## 9. Modelagem de Dados

Persistência própria (índice SQLite de arquivos já copiados). Plano detalhado: `backup-incremental-data-model.md`.

> **Nota de revisão:** esta seção **não** foi re-gravada. O índice já precisa do tamanho de cada arquivo para detectar mudanças (mtime + tamanho), portanto a RN-01 por espaço tende a **não exigir mudança de schema** — confirmar contra `backup-incremental-data-model.md` antes de qualquer alteração.

---

## 10. Estratégia de Entregas por Fases (Milestones)

### Marco 1 — Backup incremental funcional

**O que o usuário vê:**

```bash
backup --src ./docs --dst E:\
# → "Copiados: 42, Ignorados: 0, Erros: 0, Espaço: 128.4 MB"
```

**Comando de verificação:**

```bash
pytest tests/test_backup_e2e.py
```

**Critério de aceite:**
- Segunda execução sem mudanças copia 0 arquivos
- Backup cujo total de dados excede o limite de espaço (RN-01) aborta **antes** de copiar, com mensagem que pede subdivisão da origem *(inferido, decorrente da RN-01)*

**Planos referenciados:** Etapa 1 de `backup-incremental-code-model.md` + `backup-incremental-test-plan.md` (com o caso da RN-01 por espaço)

**Arquivos criados:**

```
backup/cli/main.py
backup/scanner/scan.py
backup/copier/copy.py
```

| Marco | O que entrega | Comando de verificação | Dias |
|---|---|---|---|
| 1 | Backup incremental funcional | `pytest tests/test_backup_e2e.py` | 3 |
