# Transcript — Revisão do conjunto "Backup Incremental" (mudança de regra: limite por espaço)

Fluxo aplicado: **skill-spec → etapa 5 (Revisão de spec existente)**.

## 1. O que foi lido

Arquivos de entrada (todos lidos integralmente antes de qualquer escrita):

- `backup-tool-spec.md` — spec principal (10 seções).
- `backup-incremental-code-model.md` — plano de código (`LimiteDeBackup` / `LimitePorArquivos`).
- `backup-incremental-data-model.md` — plano de dados (`ArquivoIndexado.tamanho_bytes`).
- `backup-incremental-test-plan.md` — plano de testes (T-01, T-07, T-08).

Conteúdo existente avaliado item a item; nada foi descartado sem motivo. O que a mudança **não** toca foi preservado verbatim.

## 2. Passos

1. Leitura dos 4 arquivos e mapeamento de onde a regra-limite aparece.
2. Rastreamento da origem da mudança: o cliente alterou uma **regra de negócio** → **seção 5 (RN-01)**. A partir dela, propagação por rastreabilidade:
   - RN-01 → **code-model** (o contrato do método que checa o limite muda), e
   - RN-01 → **test-plan** (caso que rastreia a RN-01 muda).
3. Proposta do **diff/lista de mudanças antes de reescrever** (seção 4 deste transcript).
4. Regravação **apenas** dos arquivos afetados: `backup-tool-spec.md` e `backup-incremental-code-model.md` + `backup-incremental-test-plan.md`.
5. `backup-incremental-data-model.md` **não foi alterado** — ver seção 5.

## 3. Onde a regra antiga aparecia (base do diff)

| Arquivo | Trecho afetado (antes) |
|---|---|
| `backup-tool-spec.md` | RN-01: "processa no máximo **5000 arquivos**; acima disso, aborta…" |
| `backup-incremental-code-model.md` | classe `LimitePorArquivos`; contrato `excedido(qtd_arquivos: int)` → "ultrapassa **5000 arquivos**" |
| `backup-incremental-test-plan.md` | T-07: "Plano com **5001 arquivos**" → "Aborta… reporta o **excesso**" |
| `backup-incremental-data-model.md` | `ArquivoIndexado.tamanho_bytes` — **já existe**, nada a mudar |

## 4. Diff proposto (antes de reescrever)

### 4.1 `backup-tool-spec.md` (seção 5 + critério do Marco 1)

```diff
 | **RN-01** | Um backup processa no máximo 5000 arquivos; acima disso, aborta e pede para o usuário subdividir |
+| **RN-01** | Um backup processa no máximo 50 GiB de dados — a soma de `tamanho_bytes` dos arquivos do plano;
+  quando essa soma ultrapassa o teto, aborta antes de copiar e pede para o usuário subdividir a origem.
+  *(Regra alterada pelo cliente: limite por espaço usado — bytes somados — e não mais por número de arquivos.
+  O cliente fixou a unidade, mas não informou o número; o teto de 50 GiB é **inferido**.)* |

 | Cenário | Comportamento esperado |
 |---|---|
 | Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
+| Plano cuja soma de `tamanho_bytes` é exatamente igual ao teto | O backup prossegue: o limite só é excedido quando a soma é estritamente maior que o teto (inferido) |

 **Critério de aceite:**
 - Segunda execução sem mudanças copia 0 arquivos
+- Plano cuja soma de `tamanho_bytes` ultrapassa o teto (50 GiB) é abortado antes de qualquer cópia, com o excesso reportado em bytes
```

### 4.2 `backup-incremental-code-model.md` (classes + contrato do método)

```diff
 LimiteDeBackup
-└── LimitePorArquivos   # regra atual: conta arquivos do plano
+└── LimitePorEspaco     # regra atual: soma o tamanho_bytes do plano

-| `LimiteDeBackup.excedido` | `(qtd_arquivos: int) -> bool` | True quando o plano ultrapassa 5000 arquivos; a cópia não inicia |
+| `LimiteDeBackup.excedido` | `(bytes_usados: int) -> bool` | True quando a soma de `tamanho_bytes` do plano ultrapassa o teto (50 GiB); a cópia não inicia |
-| `Scanner.listar` | `() -> Iterable[Arquivo]` | Devolve cada arquivo com `caminho`, `mtime` e `tamanho_bytes` |
+| `Scanner.listar` | `() -> Iterable[Arquivo]` | Devolve cada arquivo com `caminho`, `mtime` e `tamanho_bytes` (já fornece o insumo da soma do limite) |
```

### 4.3 `backup-incremental-test-plan.md` (caso que rastreia a RN-01)

```diff
-| **T-07** | RN-01 | unit | Plano com 5001 arquivos | Aborta antes de copiar e reporta o excesso |
+| **T-07** | RN-01 | unit | Plano cuja soma de `tamanho_bytes` ultrapassa 50 GiB | Aborta antes de copiar e reporta o excesso em bytes |
+| **T-09** | Caso de Borda | unit | Plano cuja soma de `tamanho_bytes` é exatamente o teto (50 GiB) | Backup prossegue (o teto não é excedido) |

 ### Etapa 1 — Núcleo
-**Casos:** T-01, T-07
+**Casos:** T-01, T-07, T-09
```

### 4.4 `backup-incremental-data-model.md`

Sem diff. Nenhuma linha muda (ver justificativa abaixo).

## 5. Por que o plano de dados NÃO foi reescrito

`ArquivoIndexado` já guarda `tamanho_bytes` (usado hoje só para detectar mudança de conteúdo). O novo limite **reaproveita esse mesmo campo** — não exige coluna nova, índice novo nem migration. Logo a Modelagem de Dados não é fonte nem alvo da mudança e permanece **inalterada**: nenhuma migration, nenhuma entidade e nenhuma relação muda. O arquivo é reproduzido no conjunto sem edição (conteúdo idêntico ao original).

Idem para seções 1–4, 6, 7 e 9 da spec, os ADRs, o RF-02, os NFRs e o caso de borda "arquivo alterado durante a cópia": preservados verbatim.

## 6. Suposições (assumidas — sem usuário interativo)

| # | Suposição | Por quê / status |
|---|---|---|
| A1 | O teto de espaço é **50 GiB** | **Inferido.** O cliente definiu a unidade ("bytes somados"), não o número. Marcado como inferido na RN-01 e no plano de testes. Ajustável pelo cliente trocando o valor da constante. |
| A2 | O teto é excedido apenas quando a soma é **estritamente maior** que o limite | Inferido (semântica comum de "no máximo N"). Virou caso de borda explícito + teste T-09. |
| A3 | A comparação soma `tamanho_bytes` **do plano** (arquivos a copiar), não do destino inteiro | A regra antiga contava "arquivos do plano"; mantido o mesmo escopo do conjunto avaliado. |
| A4 | O destino do sumário/mensagem de erro passa a reportar o **excesso em bytes** | Consequência direta de A1 (o antigo reportava "excesso" de arquivos). |
| A5 | Não há mudança na assinatura de `Copier.copiar` nem no `Resumo` | A regra limita antes da cópia; os contadores copiados/ignorados/erros (RF-02) não mudam. |
| A6 | O slug dos planos permanece `backup-incremental` | Nomes de arquivo já existentes, não renomeados. |

## 7. Rastreabilidade da mudança

```
Pedido do cliente (limite por espaço)
        └─► SPEC §5 / RN-01            (fonte — regra de negócio)
                ├─► spec §5 (caso de borda: soma == teto) + §10 (critério do Marco 1)
                ├─► code-model: LimitePorEspaco / excedido(bytes_usados) -> bool
                └─► test-plan: T-07 (RN-01) + T-09 (caso de borda)

data-model (§9) — NÃO tocado: já guarda tamanho_bytes
```

## 8. Arquivos entregues

| Arquivo | Ação |
|---|---|
| `backup-tool-spec.md` | **Atualizado** (RN-01 por espaço + caso de borda + critério do Marco 1) |
| `backup-incremental-code-model.md` | **Atualizado** (`LimitePorEspaco`, `excedido(bytes_usados: int) -> bool`) |
| `backup-incremental-test-plan.md` | **Atualizado** (T-07 para bytes; novo T-09; etapa 1) |
| `backup-incremental-data-model.md` | **Inalterado** (reproduzido verbatim) |
| `transcript.md` | Este arquivo |
