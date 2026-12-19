# Transcript — Revisão da spec Backup Incremental

Tarefa: "O cliente mudou uma regra de negócio: agora o limite de backup é por
espaço usado, não por número de arquivos. Atualiza a spec."

## Passos executados

1. Li a skill (`CODE/skill-spec/SKILL.md`) e o template obrigatório
   `references/core-sections.md`. Como o projeto **não tem IA**, nenhuma
   referência condicional (`agentic-systems.md` / `python-ai-api.md`) se aplica;
   abri `references/rf-nfr-baseline.md` na seção **CLI** (aplicável) para
   conferir os RF/NFR de baseline já refletidos na spec original.
2. Classifiquei a tarefa como **revisão de spec existente** (fluxo etapa 5), não
   como geração nova: o pedido é uma edição de conteúdo, não uma spec do zero.
3. Li `evals/files/backup-tool-spec.md`, localizei o que a mudança toca e
   **propus o diff antes de reescrever** (abaixo), preservando todo o conteúdo
   já correto.
4. Reescrevi apenas a spec principal. **Não fabriquei** os planos separados
   referenciados (code-model, data-model, test-plan — não foram fornecidos) e
   registrei o impacto de cada um na seção "Impacto nos planos".
5. Mantive o arquivo com o **mesmo nome** de origem (`backup-tool-spec.md`) —
   revisão preserva a identidade do arquivo. Observação: as referências internas
   a planos usam o prefixo `backup-incremental-*` (slug diferente), incoerência
   que já existia na spec original e que **não** "corrigi" aqui para não quebrar
   os links.

## Diff proposto (antes de reescrever)

Fonte da mudança: **seção 5 — Regras de Negócio**. Só ela (e o ADR que a
decisão força) muda; as demais seções ficam intactas.

### Seção 5 — RN-01 (antes → depois)

```diff
 ### Regras de Negócio
 
 | Regra | Descrição |
 |---|---|
-| **RN-01** | Um backup processa no máximo 5000 arquivos; acima disso, aborta e pede para o usuário subdividir |
+| **RN-01** *(pedida — alterada pelo cliente)* | Um backup processa no máximo **10 GiB de dados** (soma dos tamanhos dos arquivos a copiar); acima disso, aborta **antes de copiar** e pede para o usuário subdividir. O limite é **por espaço usado, não por número de arquivos**. |
+| **RN-02** *(inferida)* | O "espaço usado" de uma execução é a soma, em bytes, dos arquivos que seriam efetivamente copiados nesta execução. |
```

### Seção 5 — Casos de Borda (antes → depois)

```diff
 ### Casos de Borda
 
 | Cenário | Comportamento esperado |
 |---|---|
+| Soma dos arquivos a copiar excede o limite de espaço | Aborta antes de copiar; imprime o espaço necessário, o limite e a sugestão de subdividir; o índice permanece inalterado |
+| Origem com muitos arquivos, mas soma dentro do limite | Prossegue normalmente e copia tudo — contagem de arquivos deixa de ser restrição |
 | Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |
```

### Seção 2.5 — Backend (ADR novo, forçado pela mudança)

```diff
 | ADR | Decisão | Motivo |
 |---|---|---|
 | **ADR-4** | Índice de backup em SQLite ao lado do destino | Comparar rápido sem reescanear tudo |
+| **ADR-5** | O limite de RN-01 é verificado por pré-varredura da soma de bytes antes de copiar, não durante a cópia | Abortar só ao estourar durante a cópia deixaria o destino parcial; a pré-varredura é barata porque o índice já guarda o tamanho de cada arquivo |
```

### Seções inalteradas

`Título + abertura`, `1. Visão`, `2.1`–`2.4`, `2.6`–`2.8`, `3`, `4`, `6`, `7`,
`8`, `9`, `10` — copiadas **verbatim** do original. A busca por `5000` e
`arquivos` confirma que o limite antigo aparecia **somente** em RN-01.

## Impacto nos planos separados (regra da skill: só regravar o que a mudança toca)

| Plano | Tocado? | Ação |
|---|---|---|
| `backup-incremental-test-plan.md` | **Sim** — por rastreamento: a seção 5 mudou, todo caso de teste deriva de RN/Caso de Borda | **Precisa ser regravado.** Não foi fornecido no input; **não fabriquei** um plano novo (isso descartaria casos já corretos). Delta obrigatório: substituir o caso de RN-01 (limite por nº de arquivos) por casos do limite por bytes; adicionar casos para os dois Casos de Borda novos. |
| `backup-incremental-code-model.md` | **Provavelmente sim** — o contrato do método de verificação de limite muda de "contar arquivos" para "somar bytes" (ver ADR-5) | **Revisar.** Não foi fornecido; não regravei às cegas. |
| `backup-incremental-data-model.md` | **Não** — o índice já guarda tamanho por arquivo para detectar mudanças; o limite é constante/config e não altera schema | **Não regravar.** |
| Design/UX | Não se aplica — CLI sem interface visual | — |

## Premissas assumidas (sem usuário interativo)

- **Limiar numérico:** o cliente não informou o valor; assumi **10 GiB** por
  execução e marquei como **inferido**, junto com uma pergunta em aberto (valor
  exato e se o limite deve virar flag configurável).
- **Base de cálculo de "espaço usado":** soma em bytes dos arquivos a copiar
  (novos/alterados) nesta execução — não o tamanho total da origem nem o espaço
  livre do destino. Registrado como RN-02 (inferida).
- **Semântica de estouro:** mantive o comportamento original (aborto
  tudo-ou-nada, pedindo subdivisão), agora disparado pela soma de bytes e
  **antes** de copiar (ADR-5).
- **Planos ausentes:** assumido que só a spec principal foi entregue para
  revisão; por isso não recriei planos que não posso preservar.
- **Idioma:** português, seguindo a convenção da spec existente.
