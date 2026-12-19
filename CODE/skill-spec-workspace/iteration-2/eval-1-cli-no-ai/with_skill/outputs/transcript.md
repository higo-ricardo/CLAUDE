# Transcript — execução da skill `skill-spec`

**Tarefa:** gerar a spec (somente spec; implementação depois) de uma ferramenta
de linha de comando em Python que faz backup incremental de pastas para um HD
externo. Restrição explícita do usuário: **nada de IA**.

**Ambiente:** execução de avaliação, subagente sem usuário interativo. Skill lida:
`CODE/skill-spec/SKILL.md`. Referências lidas conforme a skill manda:
`references/core-sections.md` e `references/rf-nfr-baseline.md`. As referências
condicionais de IA (`agentic-systems.md`, `python-ai-api.md`) **não** foram lidas
porque a tabela da skill diz "Sem IA → nenhum" (só `core-sections.md` basta).

---

## Etapa 1 — Entrevista (substituída por suposições explícitas)

A skill exige entrevista em lote de no máximo 2 interações. Sem usuário, as
respostas foram **assumidas** e estão declaradas no topo de
`backup-incremental-spec.md` (bloco "Suposições assumidas"), marcadas no corpo
como **(pedido)** ou **(inferido)**:

| Pergunta da entrevista | Resposta assumida |
|---|---|
| Nome / objetivo | `bkinc` — backup incremental de pastas locais → HD externo |
| Tecnologias já decididas | Python 3.11+; sem IA; sem rede |
| Tipo de projeto | **CLI** (não web, não API, não PWA) |
| IA/LLM | **Nenhuma** (agêntico nem API direta) |
| Interface visual | Não há telas; superfície = terminal |

Consequências diretas (mapa tipo-de-projeto → etapas de ADR, da skill):
- CLI → **sem** plano `-design-ux.md` separado; UX de terminal descrita inline
  na Seção 6 (regra explícita da skill para CLI).
- Sem IA → **sem** `agentic-systems.md`/`python-ai-api.md`; ADR-16 registra a
  decisão "nenhum provedor externo".
- Sem API de rede → **2.6 "não se aplica, porque..."**.
- Não é PWA → **2.7 "não se aplica, porque..."**.
- Sem telas → **2.4 "não se aplica, porque..."**.

Baseline de RF/NFR: puxado da seção **CLI** de `rf-nfr-baseline.md` (`--help`
com exemplos, exit codes distintos, modo não-interativo, `--json`/`--quiet`,
idempotência, instalação como ADR) e cruzado com o domínio de backup
(incrementalidade, deleção opt-in, escrita atômica, lock, verify/restore).

---

## Etapa 2 — Montagem seção por seção

Template seguido à risca de `core-sections.md`: 10 seções numeradas na ordem,
separadas por `---`, com nota "não se aplica, porque X" onde puladas. As 8
etapas de ADR foram todas percorridas.

Decisões estruturais que viraram ADR (todas com mais de uma alternativa
razoável, como exige a regra de ouro):

| ADR | Decisão-chave |
|---|---|
| ADR-1/2 | Onboarding não-interativo; auto-init; estado vazio é sucesso |
| ADR-3..8 | Python 3.11+; **zero deps de runtime**; `src/` + hatchling; ruff/mypy; `pipx`; config no destino |
| ADR-9/10 | Ports & Adapters (núcleo puro); lock de arquivo, um escritor |
| ADR-11..16 | SQLite no destino; layout **espelhado**; mudança por size+mtime com hash opt-in; deleção opt-in; escrita atômica; **sem IA** |
| ADR-17..19 | pytest 3 camadas; cobertura 85% em `core/`; todo caso de borda vira teste |

Sinalização inferido × pedido aplicada em RF, NFR, Regras e Casos de Borda
(convenção do template). Toda linha dessas seções tem critério de aceite
concreto (comportamento observável, não "funciona bem").

---

## Etapa 3 — Entrega em múltiplos arquivos

Slug escolhido: `backup-incremental`. Arquivos gravados em
`.../iteration-2/eval-1-cli-no-ai/with_skill/outputs/`:

| Arquivo | Por que existe |
|---|---|
| `backup-incremental-spec.md` | Spec principal: seções 1–5, 7, 10 + resumo/ponteiro de 6, 8, 9 |
| `backup-incremental-data-model.md` | Seção 9 — há persistência própria (catálogo SQLite) |
| `backup-incremental-code-model.md` | Seção 8 — modelagem não-trivial (Protocolos, classes, árvore detalhada) |
| `backup-incremental-test-plan.md` | 2.8 não é "não se aplica" |
| (sem `-design-ux.md`) | **CLI não tem plano de Design/UX** (regra explícita da skill) |

Ordem de geração dos planos seguiu a skill: **dados → código → (design/UX: não
se aplica) → testes**.

---

## Etapa 4 — Construção iterativa

Esqueleto das 10 seções primeiro, com Seções 3 e 4 já preenchidas pelo baseline
da entrevista (revisáveis desde a primeira passada). A skill autoriza pular o
"confirme o esqueleto" para specs simples; como não houve IA/PWA/múltiplas
entidades relacionalmente complexas, seguiu-se direto ao preenchimento.

---

## Checklist final (auto-verificação antes de entregar)

- [x] 10 seções presentes, na ordem; 2.4/2.6/2.7 com nota "não se aplica, porque X"
- [x] 8 etapas de ADR consideradas (API e PWA explicitamente não aplicáveis)
- [x] Toda decisão de arquitetura relevante virou ADR na etapa certa
- [x] Todo RF/NFR/Regra/Caso de Borda tem critério de aceite, com inferido × pedido claro
- [x] Design/UX: inline (CLI) · Código, Dados e Testes: arquivos separados
- [x] Árvore detalhada só em `-code-model.md`; Seção 7 só nível alto
- [x] Todo caso de teste rastreia a RF/NFR/Regra/Caso de Borda/método (coluna Origem)
- [x] Milestones testáveis (o que o usuário vê + comando de verificação + critério) e com "Planos referenciados"
- [x] Planos autoexecutáveis (lendo só o arquivo)
- [x] Nenhuma seção condicional de IA incluída sem necessidade (projeto sem IA)

---

## Assunções não pedidas explicitamente (resumo)

1. Nome `bkinc` e console script `bkinc`.
2. Windows/macOS/Linux como SO alvo; HD externo compartilhado entre eles.
3. Python 3.11+ e **zero dependências de runtime** (ADR-4) — troca explícita de
   conveniência (`Typer`/`Rich`) por robustez de instalação.
4. Persistência = SQLite no destino (ADR-11) e layout espelhado legível sem a
   ferramenta (ADR-12), com a incrementalidade por size+mtime (ADR-13).
5. Deleção **opt-in** (`--delete`) — default conservador (ADR-14).
6. Mensagens de CLI em pt-BR, identificadores de código em inglês (NFR).
7. Faixa de exit codes 0–9 + 130 (Seção 6), do baseline de CLI.
8. Estimativa de ~17 dias, seis milestones.

Nenhuma suposição bloqueia a implementação: todas estão isoladas em ADRs ou
marcadas como inferidas, prontas para o usuário editar ou remover.
