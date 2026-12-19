# Mudanças propostas — `backup-tool-spec.md` (v1.0 → v1.1)

**Regra alterada pelo cliente:** o limite de um backup deixa de ser por **número de arquivos** (5000) e passa a ser por **espaço usado**.

## 1. Diff conceitual (antes → depois)

### Seção 5 — Regras de Negócio (RN-01) — *a mudança central*

**Antes:**

```
| **RN-01** | Um backup processa no máximo 5000 arquivos; acima disso, aborta e pede para o usuário subdividir |
```

**Depois:**

```
| **RN-01** | Um backup processa no máximo 50 GB de espaço usado (soma dos tamanhos dos arquivos a copiar, isto é, novos + alterados); acima disso, aborta antes de iniciar a cópia e pede para o usuário subdividir as pastas de origem |
```

Acompanha a regra uma nota de **assunção** (o cliente deu a dimensão, não o valor — adotamos 50 GB) e uma nota de implementação (o total é calculado com os tamanhos já coletados pelo `scanner`).

### Seção 5 — Casos de Borda — *novo*

Adicionada uma linha para o disparo do limite, para deixar explícito *quando* o aborto acontece (antes de copiar) e *o que* o usuário vê:

```
| Espaço usado a copiar ultrapassa o limite (RN-01) | Nada é copiado: o comando aborta com erro claro indicando o total calculado e o limite, e sugere subdividir a origem |
```

### Seção 2.8 — Testes — *propagação por rastreabilidade*

Adicionada nota informando que o caso de teste do "limite de 5000 arquivos" deve virar um caso de "limite por espaço". O arquivo `backup-incremental-test-plan.md` **não foi fornecido**, então a edição fica registrada como pendência (PA-03) em vez de reescrevermos um arquivo que não temos.

### Novas seções 11 e 12 — *bookkeeping de revisão*

- **11. Perguntas Abertas:** PA-01 (valor exato do limite), PA-02 (limite fixo ou configurável), PA-03 (atualizar o plano de teste).
- **12. Histórico de Revisões:** registra a v1.1, data e origem da mudança.

## 2. O que NÃO mudou (preservado intacto)

| Seção | Por quê |
|---|---|
| 1. Visão (problema, escopo, usuários) | Nada na mudança afeta o objetivo da ferramenta nem o público |
| 2. ADRs 2.1–2.7 | Decisões de arquitetura seguem válidas |
| 3. Requisitos Funcionais (RF-01, RF-02) | A mudança não cria nem altera comportamento funcional de cópia/resumo |
| 4. Requisitos Não Funcionais | `--json` e idempotência independentes do critério de limite |
| 6. Design e UX | Continua sendo CLI sem interface visual |
| 7. Arquitetura (`scanner`/`copier`/`cli`) | A composição dos componentes não muda |
| 8. Modelagem de Código | Paradigma/tipagem inalterados |
| 9. Modelagem de Dados (índice SQLite) | **Não precisa de mudança**: o índice já é construído a partir do `scanner`, que já coleta o tamanho de cada arquivo para detectar alterações. O limite apenas soma esses tamanhos antes da cópia — nenhum campo novo é necessário |
| 10. Milestones | Marco 1 e seus critérios não dependem do critério de limite |

## 3. Rastreabilidade

| Item da spec | Efeito da mudança | Ação |
|---|---|---|
| RN-01 (§5) | Alterado | Editado na spec |
| Caso de borda do limite (§5) | Novo | Adicionado na spec |
| Plano de teste `backup-incremental-test-plan.md` | Caso de limite muda | **Pendência PA-03** (arquivo não fornecido) |
| `backup-incremental-code-model.md` | Sem efeito direto | Não tocar |
| `backup-incremental-data-model.md` | Sem efeito (tamanho já disponível) | Não tocar |

## 4. Assunções feitas

1. **Valor do limite:** como o cliente só indicou a *dimensão* (espaço) e não o valor, adotei **50 GB** e marquei como assunção (PA-01) para confirmação.
2. **Unidade:** bytes acumulados dos arquivos a copiar (novos + alterados), não o total da pasta de origem.
3. **Momento do aborto:** antes de copiar qualquer byte, para não deixar um backup parcial.
4. **Escopo da tarefa:** apenas a spec principal, que foi o único arquivo fornecido; planos referenciados não foram reescritos.
