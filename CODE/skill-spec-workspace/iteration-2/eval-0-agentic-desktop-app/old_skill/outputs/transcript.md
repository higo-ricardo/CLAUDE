# Transcript — Eval 0 (agentic-desktop-app)

## Pedido

> "Quero montar um app desktop em Python (Flet) que ajuda freelancers a
> acompanhar propostas. Ele usa agentes de IA pra ler e-mails e resumir
> threads por cliente, e guarda tudo num banco local. Antes de eu começar a
> codar, me ajuda a fechar a arquitetura e o plano."

## Skill aplicada

`skill-snapshot-iteration-1/SKILL.md` (skill-spec). Fluxo seguido:

1. Entrevista em lote (etapa 1 da skill) — **não-interativa nesta run**; as
   respostas foram assumidas (ver seção "Premissas assumidas" da spec
   principal) e registradas como ADRs.
2. Seções 3 e 4 preenchidas a partir de `references/rf-nfr-baseline.md`
   (categoria **Desktop — Python standalone**), com itens inferidos marcados
   `(inferido)`.
3. Como o projeto é **agêntico** (o modelo decide o fluxo), lida
   `references/agentic-systems.md` antes dos ADRs de Backend/Frontend e da
   modelagem de código; framework assumido **OpenAI Agents SDK**
   (`openai-agents`).
4. Estrutura das 10 seções e dos planos segundo `references/core-sections.md`.
5. Entrega em múltiplos arquivos `.md`; planos gerados na ordem
   dados → código → design/UX → testes.

## Assunções registradas (resumo)

| # | Assunto | Assumido |
|---|---|---|
| A1 | Tipo | Desktop nativo (não web/PWA) → 2.6 (API) e 2.7 (PWA) "não se aplica" |
| A2 | IA | Agêntica (modelo decide o fluxo) → ADRs de orquestração única, tools, MAX_TURNOS, eventos |
| A3 | Framework | OpenAI Agents SDK como única camada de orquestração; provider isolado em 1 módulo |
| A4 | E-mail | IMAP somente leitura atrás de porta (evita OAuth no MVP) |
| A5 | Banco | SQLite local + SQLModel; migrações por `PRAGMA user_version` (sem Alembic, por causa do PyInstaller) |
| A6 | UI | Skill propõe do zero (sem referência do usuário) → `design-ux.md` completo |
| A7 | SO/distribuição | Windows primário; PyInstaller `one-folder` |
| A8 | Idioma | pt-BR |

## Decisões arquiteturais centrais

- **Uma única camada de orquestração agêntica** (`agentes/`), com o
  orquestrador observando `stream_run` e traduzindo em eventos de domínio —
  tools nunca publicam evento (ADR-12/ADR-22).
- **Isolamento do client do provedor**: `openai`/`agents` só importados em
  `agentes/provedor_openai.py`; o resto depende da porta `RunnerAgente`
  (ADR-20); verificável por teste (T-38).
- **Monólito modular hexagonal** com portas (`Protocol`): `ProvedorEmail`,
  `RunnerAgente`, repositórios (ADR-11).
- Topologia agêntica **Triagem → handoff → Analista** com `result.last_agent`
  rastreável (ADR-23); orçamento `MAX_TURNOS`/`TOKEN_MAXIMO_TOTAL` (ADR-25);
  validação de output em ponto único (ADR-26); conteúdo de e-mail tratado como
  dado, nunca instrução (ADR-24).

## Arquivos entregues

- `proposta-tracker-spec.md` — 10 seções (1-5, 7, 10 completas; 6, 8, 9 com
  resumo + ponteiro).
- `proposta-tracker-data-model.md` — entidades, relações, migrações, ordem.
- `proposta-tracker-code-model.md` — árvore detalhada, Protocolos, classes,
  métodos centrais, patterns, ordem de implementação.
- `proposta-tracker-design-ux.md` — wireframes, fluxos, componentes, etapas.
- `proposta-tracker-test-plan.md` — 38 casos com coluna Origem rastreável.
- `transcript.md` — este arquivo.

## Verificação de estrutura

Rodado o grader estrutural da própria skill
(`evals/grade_structural.py --eval 0`) contra a pasta `outputs/` para
confirmar as checagens determinísticas (10 seções em ordem, cabeçalho
`| ADR | Decisão | Motivo |`, 4 planos presentes, árvore detalhada só no
code-model, coluna `Origem` no test-plan, marcadores de milestone).
