# Transcript — Skill Evaluation Run (eval-0: agentic-desktop-app)

Skill seguida: `CODE/skill-spec/SKILL.md` + referências
(`core-sections.md`, `rf-nfr-baseline.md`, `agentic-systems.md`).

## Pedido do usuário

> "Quero montar um app desktop em Python (Flet) que ajuda freelancers a
> acompanhar propostas. Ele usa agentes de IA pra ler e-mails e resumir
> threads por cliente, e guarda tudo num banco local. Antes de eu começar a
> codar, me ajuda a fechar a arquitetura e o plano."

## Passos executados

1. **Leitura da skill e referências** — li `SKILL.md` e as referências que
   ele aponta (`core-sections.md` template das 10 seções + estruturas dos
   planos; `rf-nfr-baseline.md` para RF/NFR por tipo de projeto;
   `agentic-systems.md` e `python-ai-api.md` para o arquivo condicional de
   IA).
2. **Classificação do projeto (etapa 1 da skill, sem interação)** — tipo =
   app desktop (Flet) com persistência local e **IA agêntica** (o pedido diz
   "agentes de IA pra ler e-mails", ou seja, modelo decide tools/delegação).
   Por ser agêntico, o arquivo condicional aplicável é
   `agentic-systems.md` (não `python-ai-api.md`).
3. **Entrevista em lote substituída por premissas** — a skill pede no máximo
   duas interações (texto livre + múltipla escolha). Como este run não tem
   usuário interativo, assumi as respostas do bloco de múltipla escolha
   (tipo de projeto, IA agêntica + framework, interface proposta do zero) e
   registrei tudo no topo da spec em **"Premissas"**.
4. **RF/NFR/Regras a partir do baseline** — abri `rf-nfr-baseline.md` na
   seção "Desktop" e cruzei com o baseline de app com IA; os itens que vieram
   do baseline estão marcados **[inferido]** / *(inferido)* na spec, separados
   do que foi **[pedido]**.
5. **Montagem das 10 seções na ordem** — seções 1–5, 7 e 10 completas na
   spec; seções 6, 8 e 9 com resumo + ponteiro para os planos. Nenhuma seção
   pulada; 2.6 (API) e 2.7 (PWA) marcadas "não se aplica, porque X".
6. **ADRs pelas 8 etapas fixas** — 2.1 a 2.8, todas com tabela
   `| ADR | Decisão | Motivo |`. ADRs agênticos centrais: ADR-6 (camada única
   de orquestração), ADR-11 (isolamento do client do provedor), ADR-12
   (multi-provedor), ADR-15 (eventos pelo orquestrador), ADR-16
   (`MAX_TURNOS`/orçamento), ADR-17 (conteúdo externo = dado), ADR-18
   (retomada via `to_input_list()`), ADR-19 (validação em ponto único).
7. **Planos separados, na ordem dados → código → design/UX → testes** (etapa
   4 da skill: dados antes de código porque as classes referenciam os
   schemas):
   - `propostas-freelancer-data-model.md` — SQLite, entidades Pydantic,
     relações, migrations (Alembic).
   - `propostas-freelancer-code-model.md` — árvore detalhada, Protocolos,
     hierarquia, métodos centrais, patterns, ordem.
   - `propostas-freelancer-design-ux.md` — wireframes Flet, fluxos,
     componentes, etapas visuais.
   - `propostas-freelancer-test-plan.md` — coluna **Origem** rastreando cada
     caso a RF/NFR/Regra/Caso de Borda ou método.
8. **Milestones como despachante** — 5 marcos, cada um com "O que o usuário
   vê" (comando real), "Comando de verificação" e critério de aceite
   observável, referenciando as etapas dos planos.

## Assunções (sem usuário para responder)

| Tema | Assumido |
|---|---|
| Tipo de projeto | App desktop standalone (Flet), Windows primário, macOS/Linux secundários |
| IA | Sistema **agêntico**; framework **OpenAI Agents SDK** (alternativas em ADR-6) |
| Interface | Proposta do zero pela skill |
| E-mail | IMAP **somente leitura** (sem SMTP na v1) |
| Banco | **SQLite** local (não Postgres/NoSQL) |
| Idioma do produto | pt-BR |
| Valores não dados (limite de threads, teto de tokens, cobertura 80%) | Inferidos do padrão de mercado e marcados como inferidos |

## Artefatos entregues

```
propostas-freelancer-spec.md          (seções 1–5, 7, 10 completas; 6/8/9 resumo+ponteiro)
propostas-freelancer-design-ux.md
propostas-freelancer-code-model.md
propostas-freelancer-data-model.md
propostas-freelancer-test-plan.md
transcript.md
```

## Checklist final da skill

- [x] 10 seções na ordem; 2.6/2.7 marcadas "não se aplica, porque X"
- [x] 8 etapas de ADR consideradas (API/PWA "não se aplica")
- [x] Decisões relevantes viraram ADR na etapa certa
- [x] Todo RF/NFR/Regra/Caso de Borda tem critério de aceite, com inferido vs. pedido
- [x] Design/UX, Código, Dados e Testes aplicáveis viraram arquivo separado
- [x] Árvore detalhada só em `code-model`; seção 7 em nível alto
- [x] Todo caso de teste rastreia a um RF/NFR/Regra/Caso de Borda ou método
- [x] Milestones testáveis com comando de verificação e planos referenciados
- [x] Planos autoexecutáveis (implementáveis lendo só o arquivo)
- [x] Nenhuma seção condicional de IA sem necessidade real (projeto é agêntico de fato)
