# Transcript — revisão da spec (`eval-2-spec-revision`, sem skill)

## Pedido

Atualizar `backup-tool-spec.md`: o cliente mudou a regra de negócio do limite de backup — antes era **por número de arquivos**, agora é **por espaço usado**.

## Abordagem

1. **Li o arquivo existente inteiro** (`backup-tool-spec.md`, 170 linhas) antes de qualquer edição.
2. **Localizei todos os pontos atingidos pela mudança** com uma busca por `5000`, `número de arquivos`, `limite`, `espaço`:
   - Único ponto com a regra: **RN-01, seção 5**.
   - Referência indireta: **seção 2.8 (Testes)** aponta para `backup-incremental-test-plan.md`, que precisa do caso de teste correspondente.
3. **Escrevi a lista de mudanças antes de reescrever** (`changes.md`), com o diff conceitual antes/depois e a justificativa de cada seção preservada.
4. **Editei a spec de forma cirúrgica**, preservando todo o conteúdo não afetado.

## Decisão central

A mudança é uma troca de **dimensão** do limite (arquivos → bytes). O núcleo é a RN-01:

- **Antes:** máximo de 5000 arquivos.
- **Depois:** máximo de 50 GB de espaço usado (soma do tamanho dos arquivos a copiar), abortando **antes** de copiar.

O cliente não informou o **valor** do limite em espaço — só a dimensão. Assumi **50 GB** e registrei isso explicitamente como assunção a confirmar (PA-01), além de uma nota de implementação (o total é calculado com os tamanhos que o `scanner` já coleta).

## O que preservei (e por quê)

Toda seção não relacionada ficou **idêntica**: Visão, ADRs 2.1–2.7, Requisitos Funcionais, NFRs, Design/UX, Arquitetura, Modelagem de Código, Modelagem de Dados e Milestones.

Justificativa principal para **não** mexer em Modelagem de Dados: o índice SQLite é alimentado pelo `scanner`, que já coleta o tamanho de cada arquivo para detectar alterações. O limite por espaço apenas soma esses tamanhos antes da cópia, então **nenhum campo novo** é necessário. Da mesma forma, o modelo de código não muda.

## Propagação por rastreabilidade

A regra vive na seção 5, mas o **plano de teste** (`backup-incremental-test-plan.md`) contém o caso que valida o limite antigo. Como esse arquivo **não foi fornecido** (só a spec principal existia), não o reescrevi: registrei a atualização como pendência **PA-03** na spec e na tabela de rastreabilidade de `changes.md`.

## Alterações feitas no arquivo

- **§5 RN-01:** limite por espaço usado (50 GB), com nota de assunção e de implementação.
- **§5 Casos de Borda:** nova linha para o disparo do limite (aborta antes de copiar).
- **§2.8 Testes:** nota de rastreabilidade apontando a mudança do caso de teste.
- **§11 Pendências e Perguntas Abertas:** nova seção (PA-01 valor, PA-02 configurável, PA-03 plano de teste).
- **§12 Histórico de Revisões:** nova seção registrando a v1.1.

## Assunções

1. Valor do limite = **50 GB** (cliente deu só a dimensão) → PA-01.
2. Base do cálculo = bytes dos arquivos a copiar (novos + alterados), não o total da origem.
3. Aborto antes de copiar, para não gerar backup parcial.
4. Escopo = apenas a spec principal, único arquivo fornecido.

## Arquivos gerados

- `backup-tool-spec.md` — spec revisada (v1.1).
- `changes.md` — diff/lista de mudanças + rastreabilidade + preservação.
- `transcript.md` — este resumo.
