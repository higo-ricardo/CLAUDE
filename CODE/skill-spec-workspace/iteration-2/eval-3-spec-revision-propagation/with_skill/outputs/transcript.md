# Transcrição — Revisão do conjunto "Backup Incremental" (limite por espaço)

## Pedido

O cliente mudou uma regra de negócio: o limite de backup passa a ser por
**espaço usado** (soma de bytes), não mais por **número de arquivos**.
Atualizar o conjunto de spec + 3 planos separados.

## Passos executados (fluxo da skill, seção 5 — Revisão de spec existente)

1. Li a skill (`CODE/skill-spec/SKILL.md`) e os templates que ela aponta
   (`references/core-sections.md`, `references/rf-nfr-baseline.md`). É
   uma **CLI**, então: sem plano de Design/UX separado (UX de terminal vai
   inline na seção 6) e o baseline aplicável é o de CLI.
2. Li os 4 arquivos de entrada e localizei a **seção-fonte** da mudança:
   `backup-tool-spec.md` § 5 (Regras de Negócio — RN-01).
3. Rastreei o que a mudança **alcança** e o que ela **não alcança**
   (regra da skill: "Regrave só o arquivo cuja seção-fonte mudou … nunca
   reescreva um plano que a mudança não toca"):
   - `backup-tool-spec.md` — § 5 (fonte). **Alterado.**
   - `backup-incremental-code-model.md` — o **contrato do método mudou**
     (`excedido(qtd_arquivos)` → `excedido(bytes_usados)`; `LimitePorArquivos`
     → `LimitePorEspaco`). A skill autoriza regravar o code-model
     justamente quando os métodos mudam. **Alterado.**
   - `backup-incremental-test-plan.md` — a skill manda regravar por
     **rastreamento** quando a § 5 muda (o caso T-07 tem Origem = RN-01).
     **Alterado.**
   - `backup-incremental-data-model.md` — conferido: o schema **já** tem
     `tamanho_bytes: int`. Nenhum campo/relação/migration muda.
     **Não alterado** (arquivo reproduzido byte a byte).
4. Propor/verificar o diff por arquivo (abaixo) e regravar apenas os
   arquivos tocados — sem descartar conteúdo já correto.

## Suposições feitas (sem usuário interativo)

- **Unidade/valor do limite**: o cliente fixou a *unidade* ("bytes
  somados"), não o *número*. Assumi **50 GiB** (53.687.091.200 bytes) como
  valor concreto, sinalizado na spec como **inferido** e ajustável.
- **Granularidade do limite**: mantenho a semântica original — limite **por
  execução/plano**, não cumulativo no destino (o texto original era "um
  backup processa no máximo 5000 arquivos").
- **Base do cálculo**: soma de `tamanho_bytes` dos arquivos do **plano**
  (novos/alterados a copiar). O campo já existe no índice e o
  `Scanner.listar` já o devolve — por isso o data-model não muda.
- **Fronteira**: o limite é excedido apenas quando a soma é **estritamente
  maior** que 50 GiB (plano exatamente igual ao limite prossegue). Virou
  linha de Casos de Borda + caso de teste T-09.
- **Idioma**: português, seguindo os arquivos existentes.
- **Sem mudança de escopo**: não introduzi flag nova de CLI (ex.:
  `--max-bytes`) nem relatório de bytes no resumo — isso seria requisito
  novo, não propagação da mudança pedida.

## Diff proposto (aplicado)

### 1. `backup-tool-spec.md` — § 5 (fonte da mudança)

```diff
@@ Regras de Negócio
-| **RN-01** | Um backup processa no máximo 5000 arquivos; acima disso, aborta e pede para o usuário subdividir |
+| **RN-01** | Um backup processa no máximo 50 GiB de dados — a soma de `tamanho_bytes` dos arquivos do plano; acima disso, aborta antes de copiar e pede para o usuário subdividir a origem. *(limite por espaço usado; valor de 50 GiB inferido — o cliente fixou a unidade, não o número)* |

@@ Casos de Borda
 | Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
+| Plano cuja soma de `tamanho_bytes` é exatamente igual ao limite (50 GiB) | O backup prossegue — o limite só é excedido quando a soma é **estritamente maior** que 50 GiB |

@@ § 10 · Marco 1 · Critério de aceite
 - Segunda execução sem mudanças copia 0 arquivos
+- Plano que soma mais de 50 GiB é abortado antes de qualquer cópia, com o excesso reportado
```

### 2. `backup-incremental-code-model.md` — contrato do método mudou

```diff
@@ Classes e Hierarquia
 LimiteDeBackup
-└── LimitePorArquivos   # regra atual: conta arquivos do plano
+└── LimitePorEspaco     # regra atual: soma tamanho_bytes do plano

@@ Métodos Centrais
-| `LimiteDeBackup.excedido` | `(qtd_arquivos: int) -> bool` | True quando o plano ultrapassa 5000 arquivos; a cópia não inicia |
+| `LimiteDeBackup.excedido` | `(bytes_usados: int) -> bool` | True quando a soma de `tamanho_bytes` do plano ultrapassa o limite (50 GiB); a cópia não inicia |
-| `Scanner.listar` | `() -> Iterable[Arquivo]` | Devolve cada arquivo com `caminho`, `mtime` e `tamanho_bytes` |
+| `Scanner.listar` | `() -> Iterable[Arquivo]` | Devolve cada arquivo com `caminho`, `mtime` e `tamanho_bytes` (já fornece o insumo do limite) |
```

### 3. `backup-incremental-test-plan.md` — rastreamento de RN-01

```diff
@@ Casos de Teste
-| **T-07** | RN-01 | unit | Plano com 5001 arquivos | Aborta antes de copiar e reporta o excesso |
+| **T-07** | RN-01 | unit | Plano cuja soma de `tamanho_bytes` excede 50 GiB | Aborta antes de copiar e reporta o excesso em bytes |
 | **T-08** | Caso de Borda | integration | Arquivo alterado durante a cópia | Erro registrado; os demais arquivos continuam |
+| **T-09** | Caso de Borda | unit | Plano cuja soma de `tamanho_bytes` é exatamente o limite (50 GiB) | Backup prossegue (o limite não é excedido) |

@@ Etapa 1 — Núcleo
-**Casos:** T-01, T-07
+**Casos:** T-01, T-07, T-09
```

### 4. `backup-incremental-data-model.md` — **sem alteração**

```diff
(nenhum diff — `ArquivoIndexado.tamanho_bytes: int` já existe; nenhuma
migration nova. Arquivo reproduzido idêntico à entrada.)
```

## Rastreabilidade da mudança

- RN-01 (spec § 5) → `LimitePorEspaco.excedido` (code-model) → T-07 (test-plan).
- Novo Caso de Borda (fronteira exata) → T-09 (test-plan).
- Marco 1 (§ 10) ganhou critério de aceite e continua referenciando o
  test-plan, que cobre a regra.

## Checklist final (skill)

- [x] Arquivo regravado só quando a seção-fonte mudou — spec § 5, code-model
      (método mudou), test-plan (rastreamento).
- [x] Plano não tocado pela mudança (data-model) **não** foi reescrito.
- [x] Nenhum conteúdo correto descartado; diffs mínimos e localizados.
- [x] Todo caso de teste (T-07, T-09) rastreia a RN-01 / Caso de Borda.
- [x] Inferido vs. pedido sinalizado (valor de 50 GiB marcado como inferido).
- [x] Convenção de idioma e de formato dos arquivos existentes preservada.
