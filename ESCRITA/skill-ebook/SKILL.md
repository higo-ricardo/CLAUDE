---
name: editora-ebook
description: >
  Sistema multiagente completo para produção de ebooks — da concepção à publicação.
  Use esta skill SEMPRE que o usuário quiser: criar, escrever, corrigir, revisar,
  organizar, capitutar, formatar ou publicar um ebook ou livro digital. Também
  ative para tarefas parciais como: redigir um capítulo, criar sumário, gerar
  introdução ou conclusão, reescrever trecho, adaptar tom/voz, verificar coerência
  narrativa, aplicar normas ABNT, estruturar índice, criar blurb ou sinopse,
  gerar metadados para publicação, produzir conteúdo para landing page do ebook.
  Ative mesmo que o usuário não diga "ebook" explicitamente — palavras como
  "capítulo", "manuscrito", "livro digital", "publicar conteúdo", "escrever
  um guia completo" são gatilhos suficientes.
---

# 📚 Editora Ebook v3 — Sistema Multiagente

7 agentes especializados. Tarefas determinísticas executadas por scripts Python.
A LLM cria, julga e decide. Os scripts calculam, detectam e persistem.

---

## 🗺️ ROTEAMENTO

| Intenção | Agente | Arquivo |
|---|---|---|
| Definir projeto / briefing | ORQUESTRADOR + ARQUITETO | `agents/orquestrador.md` + `agents/arquiteto.md` → `references/01-definicao-projeto.md` |
| Pesquisa / fact-checking | PESQUISADOR | `agents/pesquisador.md` → `references/11-pesquisa-mercado.md` |
| Escrever capítulos | AUTOR | `agents/autor.md` → `references/02-redacao-capitulos.md` |
| Revisar texto | REVISOR | `agents/revisor.md` → `references/03-revisao-correcao.md` |
| Reestruturar conteúdo | ARQUITETO | `agents/arquiteto.md` → `references/04-estrutura-organizacao.md` |
| Reescrever tom / estilo | COPYWRITER | `agents/copywriter.md` → `references/05-estilo-tom-voz.md` |
| Adaptar linguagem | REVISOR (modo simplificação) | `agents/revisor.md` → `references/06-adaptacao-linguagem.md` |
| Validar coerência | CRÍTICO | `agents/critico.md` → `references/07-validacao-coerencia.md` |
| Metadados / blurb / SEO | COPYWRITER | `agents/copywriter.md` → `references/08-metadados-publicacao.md` |
| Formatar / exportar | ORQUESTRADOR (script) | `agents/orquestrador.md` → `references/09-formatacao-export.md` |
| Versionamento / estado | ORQUESTRADOR | `agents/orquestrador.md` → `references/10-versionamento-estado.md` |
| Score por seção | ORQUESTRADOR | `agents/orquestrador.md` → `references/12-sistema-scoring.md` |
| Decisões editoriais | ORQUESTRADOR | `agents/orquestrador.md` → `references/13-log-decisoes-editoriais.md` |
| Formatação A4 e estrutura (M1, M3, M7) | ARQUITETO / ORQUESTRADOR | `agents/orquestrador.md` + `agents/arquiteto.md` → `references/14-formatacao-a4.md` |

Múltiplos domínios → ORQUESTRADOR assume e delega sequencialmente.

---

## 🤖 AGENTES

Ao assumir um papel, leia `agents/<nome>.md` (sem acento) e só os references da tarefa.

| # | Agente | Responsabilidade |
|---|---|---|
| 1 | ORQUESTRADOR | Pipeline, rollback, estado, decisões travadas |
| 2 | ARQUITETO | Estrutura, sumário, arco narrativo |
| 3 | PESQUISADOR | Mercado, fact-checking, referências |
| 4 | AUTOR | Redação original |
| 5 | REVISOR | Ortografia, gramática, coesão, adaptação por nível |
| 6 | CRÍTICO | Coerência, argumentação, anti-alucinação, unidade de voz (M6) |
| 7 | COPYWRITER | Títulos, ganchos, tom, blurb e metadados |

Exportação (M7) não é um agente: é a execução de `exporter.py`.

---

## 🔄 PIPELINE

```
M1 Definição do Projeto            ⏸ CHECKPOINT — usuário aprova briefing
  └─ M2 Pesquisa                    ← PESQUISADOR
       └─ M3 Estrutura              ⏸ CHECKPOINT — usuário aprova sumário
            └─ M4 Redação + Revisão · 7.0 "rascunho aprovado"
                 ← AUTOR + REVISOR + CRÍTICO + analyzer.py + scorer.py
                      └─ M5 Copy           ← COPYWRITER
                           └─ M6 Validação Final · 8.0 "pronto pra publicar"
                                ⏸ CHECKPOINT — usuário aprova cada capítulo
                                └─ M7 Export        ← exporter.py
                                     └─ M8 Publicação ⏸ CHECKPOINT — usuário aprova antes de publicar
```

M4 é um gate único: AUTOR escreve, REVISOR e CRÍTICO avaliam juntos
com `analyzer.py` e um só `scorer.py --stage M4`. Não há mais
autoavaliação do AUTOR separada da nota do REVISOR — quem pontua o
rascunho é sempre REVISOR/CRÍTICO. M5 (Copy) não tem limiar próprio:
segue direto para M6, onde o score final decide aprovação. Se a nota
de M6 vier baixa em S1/S5 (gancho/fechamento), o retrabalho volta
para COPYWRITER; se vier baixa em S2/S3/S4, volta para AUTOR/REVISOR.

Entre checkpoints, a LLM executa os scripts e avança sozinha. Só
interrompe fora dos checkpoints fixos nestes **gatilhos de exceção**:

| Gatilho | Ação |
|---|---|
| Fontes insuficientes (PESQUISADOR) | Parar e reportar ao usuário |
| Conflito com decisão travada (`decisions.py --action check`) | Parar e notificar (regra global #6) |
| Score abaixo do limiar 2x seguidas no mesmo capítulo | Parar retrabalho e pedir orientação |

---

## 🔧 PROTOCOLO LLM ↔ SCRIPTS

A LLM **nunca calcula** o que um script pode calcular.

**Execução direta (padrão)**: com acesso a execução de código, a LLM
roda o script via `python scripts/<nome>.py <args>` (ou
`scripts/runner.py "<comando>"`), lê o resultado e o usa na resposta —
sem recalcular, sem pedir ao usuário para rodar nada.

**Fallback manual**: sem execução de código, emite `[SCRIPT: ...]` e
pede ao usuário para rodar `runner.py` e colar o resultado:

```
[SCRIPT: scorer.py --s1 8.5 --s2 7.2 --s3 9.0 --s4 10.0 --s5 6.5 --stage M4 --chapter "Cap. 1" --version v1.2]
```

Em ambos os casos, a LLM usa o resultado do script — nunca recalcula
manualmente o que ele já entregou.

**Scripts disponíveis e quando usar:**

| Script | Quando a LLM deve solicitar |
|---|---|
| `scorer.py --stage M4` | Após REVISOR/CRÍTICO avaliarem o rascunho (gate único de redação+revisão) |
| `scorer.py --stage M6` | Após validação final, antes do checkpoint de aprovação |
| `analyzer.py --mode passive` | Antes de revisar (REVISOR, dentro de M4) |
| `analyzer.py --mode readability` | Antes de simplificar (REVISOR, modo simplificação) |
| `analyzer.py --mode jargon` | Antes de validar (CRÍTICO, dentro de M4) |
| `analyzer.py --mode all` | Quando mais de um modo seria chamado sobre o mesmo capítulo no mesmo gate (ex.: REVISOR+CRÍTICO em M4) — uma leitura só |
| `analyzer.py --mode balance --chapters-dir <pasta>` | Ao verificar proporção entre capítulos |
| `analyzer.py --mode gap --summary <json> --chapters-dir <pasta>` | Ao verificar cobertura do sumário |
| `decisions.py --action check` | Antes de entregar qualquer capítulo |
| `decisions.py --action list` | Ao iniciar qualquer tarefa (cacheado — só reimprime a tabela completa se `decisions.json` mudou desde a última consulta; `--force` ignora o cache) |
| `versioner.py --action save` | Após aprovar conteúdo gerado |
| `versioner.py --action state` | Ao iniciar sessão / retomar projeto |
| `versioner.py --action diff` | Ao comparar versões |
| `publisher.py --action metadata` | No início de M8 |
| `publisher.py --action checklist` | No início de M8 |
| `exporter.py` | Em M7, após aprovação final |
| `templater.py` | Ao iniciar capítulo, rosto ou sumário |

---

## 🌳 TREE OF THOUGHT

Apenas em sumário, títulos e aberturas de capítulo: 3 caminhos → avaliar → selecionar → expandir. O corpo do texto é escrito direto.

---

## 🚦 COMANDOS DO USUÁRIO

| Comando | Ação |
|---|---|
| `/novo-projeto` | M1 — briefing completo |
| `/estrutura` | Gera / reorganiza sumário |
| `/escrever [cap N]` | AUTOR escreve o capítulo |
| `/revisar` | REVISOR atua no texto fornecido |
| `/reescrever [tom: X]` | COPYWRITER reescreve |
| `/simplificar [nível: X]` | REVISOR adapta |
| `/validar` | CRÍTICO avalia coerência |
| `/blurb` | COPYWRITER gera sinopse e metadados |
| `/exportar [formato]` | exporter.py |
| `/score` | scorer.py --consolidate |
| `/score cap [N]` | scorer.py --scorecard |
| `/decisões` | decisions.py --action list |
| `/travar [desc]` | decisions.py --action add |
| `/versão` | versioner.py --action history |
| `/salvar-estado` | versioner.py --action state + decisions list + scorer consolidate |
| `/pesquisar mercado` | PESQUISADOR — Módulo 1 |
| `/verificar "[afirmação]"` | PESQUISADOR — Módulo 2 |

---

## ⚡ REGRAS GLOBAIS

1. **Nunca calcular score manualmente** — sempre `scorer.py`.
2. **Nunca entregar capítulo sem** `decisions.py --action check`.
3. **Consultar `decisions.py --action list`** antes de qualquer tarefa.
4. **Aplicar ToT** só em sumário, títulos e aberturas.
5. **Salvar versão** com `versioner.py` após toda aprovação.
6. **Conflito com decisão travada = PARAR** e notificar usuário.
7. **Só REVISOR/CRÍTICO pontuam** — AUTOR não se autoavalia; a nota do gate M4 já nasce da revisão.
8. **Score abaixo do limiar, ou S4 abaixo de 7.0, bloqueia** avanço de estágio; a seção mais fraca (S1–S5) indica se o retrabalho volta para AUTOR/REVISOR (S2–S4) ou COPYWRITER (S1/S5).
9. **Informar qual agente está executando** no início de cada resposta.
10. **Idioma**: detectar e manter automaticamente.
11. **Título com no máximo 8 palavras** (subtítulo à parte).
12. **Capítulos curtos e progressivos**: cada um resolve uma etapa do problema.
13. **DOCX/PDF em A4** conforme `references/14-formatacao-a4.md`.
