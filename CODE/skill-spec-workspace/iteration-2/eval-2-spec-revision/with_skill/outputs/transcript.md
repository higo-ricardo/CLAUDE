# Transcript — Revisão da spec de Backup Incremental (limite por espaço)

Executado seguindo a skill `skill-spec`, **etapa 5 (Revisão de spec existente)**.
Tarefa: o cliente mudou uma regra de negócio — o limite de backup passa a ser
**por espaço usado**, não por número de arquivos. Atualizar a spec.

> **Nota de escopo desta execução:** nenhum usuário interativo. As escolhas em
> aberto foram decididas de forma razoável e estão listadas em *Premissas*.
> O arquivo alterado é a spec principal. Os planos referenciados
> (`backup-incremental-code-model.md`, `backup-incremental-data-model.md`,
> `backup-incremental-test-plan.md`) **não foram fornecidos**; por isso não
> foram re-gravados (ver *Propagação* abaixo).

---

## 1. Passos executados (etapa 5 da skill)

1. **Ler o arquivo existente** — `backup-tool-spec.md` (170 linhas), identificando
   as 10 seções e o que cada uma contém.
2. **Ler o template e o baseline** — `references/core-sections.md` (template das
   10 seções e dos planos) e `references/rf-nfr-baseline.md` (baseline para CLI,
   tipo de projeto identificado: **CLI Python + Click, sem IA**).
3. **Identificar o que muda e o que não muda** — a única regra de negócio
   existente é a **RN-01**, na seção 5. É exatamente ali que o cliente pediu a
   mudança. Nenhum ADR, RF, NFR ou seção estrutural é contradito pela mudança.
4. **Propor o diff antes de reescrever** — ver §4.
5. **Re-gravar apenas o arquivo cuja seção-fonte mudou** — a seção 5 pertence à
   spec principal (`backup-tool-spec.md`), que é o único arquivo re-gravado.
6. **Rastrear a propagação** — mudança na seção 5 propaga por rastreabilidade
   para os casos de teste; **não** para os planos de código e de dados (ver §5).

### O que existe e o que falta na spec recebida

| Seção | Estado | Ação nesta revisão |
|---|---|---|
| 1. Visão | Completa | preservada |
| 2. ADRs (2.1–2.8) | Completa | preservada |
| 3. Requisitos Funcionais | Completa | 1 ajuste por ripple no RF-02 (inferido) |
| 4. Requisitos Não Funcionais | Completa | preservada |
| 5. Regras de Negócio e Casos de Borda | Completa | **mudança principal (RN-01) + caso de borda** |
| 6. Design e UX | "Não se aplica" (CLI) | preservada |
| 7. Arquitetura | Completa (nível alto) | preservada |
| 8. Modelagem de Código | Resumo + ponteiro | preservada + nota de revisão |
| 9. Modelagem de Dados | Resumo + ponteiro | preservada + nota de revisão |
| 10. Milestones | Completa | 1 critério de aceite acrescentado (inferido) |

Observação de consistência (não alterada): o título e os planos usam o slug
`backup-incremental`, mas o arquivo recebido chama-se `backup-tool-spec.md`.
Mantive o nome de arquivo original para não renomear o artefato do usuário.

---

## 2. Premissas (assumidas sem usuário)

1. **Métrica "espaço usado"** = soma do tamanho (bytes) dos arquivos que serão
   copiados na execução, apurada **antes** de copiar. (Alternativa descartada:
   espaço acumulado já ocupado no destino — exigiria um teto diferente e não
   casa com o comportamento original de "abortar e pedir para subdividir".)
2. **Valor do limite = 50 GB** (inferido). O cliente mudou a *unidade*, mas não
   informou o *número*. Sinalizado na spec como inferido; confirmar.
3. **Comportamento preservado**: continuar abortando (sem cópia parcial) e
   pedindo para o usuário subdividir a origem — só mudou a métrica.
4. **Pré-verificação**: como o limite é checado antes de copiar, a execução que
   estoura o limite **não copia nada** (não há cópia parcial).
5. **Ripple no RF-02 e no Marco 1** proposto como inferido para tornar a nova
   regra observável; pode ser revertido sem afetar a mudança central (RN-01).

---

## 3. Mudanças aplicadas (resumo)

- **RN-01 (seção 5, obrigatória):** limite por **número de arquivos (5000)** →
  limite por **espaço (50 GB de dados, pré-verificado)**.
- **Caso de borda novo (seção 5, inferido):** um único arquivo maior que o
  limite → aborta antes de copiar e reporta.
- **RF-02 (seção 3, inferido):** resumo passa a incluir o **espaço total
  copiado**.
- **Marco 1 (seção 10, inferido):** critério de aceite do aborto por limite de
  espaço.
- **Notas de revisão nas seções 2.8 / 8 / 9:** registram a propagação (testes) e
  a não-propagação (código/dados) — sem re-gravar os planos.

---

## 4. Diff proposto (antes → depois)

```diff
--- backup-tool-spec.md (original)
+++ backup-tool-spec.md (revisado)
@@ ## 3. Requisitos Funcionais
-| **RF-02** | Exibir resumo ao final (copiados, ignorados, erros) | Resumo impresso com os três contadores |
+| **RF-02** | Exibir resumo ao final (copiados, ignorados, erros) e o espaço total copiado | Resumo impresso com os três contadores e o total em bytes (formato legível) |
+
+*(O "espaço total copiado" no RF-02 é inferido: decorre da RN-01 por espaço...)*

@@ ## 5. Regras de Negócio e Casos de Borda
 ### Regras de Negócio
-| **RN-01** | Um backup processa no máximo 5000 arquivos; acima disso, aborta e pede para o usuário subdividir |
+| **RN-01** | Um backup processa no máximo 50 GB de dados — soma do tamanho dos arquivos a copiar, verificada antes de iniciar a cópia; acima disso, aborta sem copiar nada e pede para o usuário subdividir a origem |
+
+*(...limite por espaço é pedido do cliente; valor de 50 GB é inferido...)*

 ### Casos de Borda
 | Cenário | Comportamento esperado |
 | Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
+| Um único arquivo a copiar já é maior que o limite de espaço | Aborta antes de copiar qualquer arquivo e reporta o arquivo e o limite excedido *(inferido)* |

@@ ## 8. Modelagem de Código
 Paradigma funcional; tipagem exigida (mypy). Plano detalhado: `backup-incremental-code-model.md`.
+
+> Nota de revisão: seção NÃO re-gravada. A mudança pode alterar o contrato do
+> método que aplica o limite (contagem → soma de bytes); verificar o plano.

@@ ## 9. Modelagem de Dados
 Persistência própria (índice SQLite de arquivos já copiados). Plano detalhado: `backup-incremental-data-model.md`.
+
+> Nota de revisão: seção NÃO re-gravada. O índice já guarda tamanho de arquivo
+> (mtime + tamanho), então a RN-01 tende a não mudar o schema.

@@ ## 10. Milestones / Marco 1
 **Critério de aceite:**
 - Segunda execução sem mudanças copia 0 arquivos
+- Backup cujo total de dados excede o limite de espaço (RN-01) aborta antes de copiar, com mensagem que pede subdivisão da origem *(inferido)*

 **O que o usuário vê:**
-# → "Copiados: 42, Ignorados: 0, Erros: 0"
+# → "Copiados: 42, Ignorados: 0, Erros: 0, Espaço: 128.4 MB"
```

### Linha central (RN-01)

| | Antes | Depois |
|---|---|---|
| Métrica | número de arquivos | espaço usado (bytes) |
| Limite | 5000 arquivos | 50 GB (inferido) |
| Verificação | contagem na varredura | soma de tamanhos, antes de copiar |
| Ação ao estourar | aborta e pede subdivisão | aborta (sem cópia parcial) e pede subdivisão |

---

## 5. Propagação da mudança (rastreabilidade)

- **`backup-incremental-test-plan.md` — SERÁ re-gravado (por rastreabilidade).**
  A seção 5 é fonte obrigatória de caso de teste: a linha de RN-01 tem de virar
  pelo menos um caso. Como o plano não foi fornecido, registro aqui o **delta
  proposto** (a ser aplicado ao arquivo real):
  - `T-XX | RN-01 | integration | Total a copiar ultrapassa o limite de espaço | Aborta antes de copiar; nenhum arquivo é copiado; mensagem pede subdivisão`
  - `T-XX | RN-01 (caso de borda) | unit | Um único arquivo maior que o limite | Aborta e reporta o arquivo e o limite excedido`
  - caso existente que verificava "5000 arquivos" deve ser **substituído** pelo
    caso de limite por espaço (não duplicar).
- **`backup-incremental-code-model.md` — só se o contrato de método mudar.**
  Provável troca de "contar arquivos" para "somar bytes" no método do limite.
  Verificar o arquivo; **não** re-gravar às cegas.
- **`backup-incremental-data-model.md` — não tocado.** O índice já usa o tamanho
  do arquivo para detectar mudanças; não há evidência de mudança de schema.

Conforme a skill: *"nunca reescreva um plano que a mudança não toca"* — por isso
os planos ausentes **não** foram gerados de novo. Gerar código/dados aqui seria
regeneração desnecessária; o test-plan é o único plano realmente tocado, e o
delta acima fica registrado para aplicação no arquivo real.

---

## 6. Checklist final da skill (aplicado a esta revisão)

- [x] As 10 seções presentes, na ordem — nenhuma pulada
- [x] As 8 etapas de ADR consideradas (API/PWA "não se aplica")
- [x] Nenhuma decisão de arquitetura nova → nenhum ADR novo necessário
- [x] RN-01 com critério observável; inferido (50 GB, ripple) **vs.** pedido (métrica) separados
- [x] Design/UX "não se aplica" (CLI), Dados/Código não re-gravados; test-plan sinalizado
- [x] Seção 7 segue só em nível alto
- [x] Marco 1 testável, com comando de verificação e critério
- [x] Planos anteriores preservados; nenhum plano não afetado reescrito

---

## 7. Itens abertos (para o usuário confirmar)

1. Valor do limite de espaço (usei **50 GB** como inferido).
2. Definição exata de "espaço usado" (soma a copiar × espaço acumulado no destino).
3. Se o resumo (RF-02) deve mesmo passar a mostrar o espaço copiado.
4. Nome do arquivo/planos: slug `backup-incremental` × arquivo `backup-tool-spec.md`.
