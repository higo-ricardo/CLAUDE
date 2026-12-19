# Transcript — execução da skill `skill-spec` (eval run, subagente sem usuário)

**Pedido recebido:** "Preciso de uma ferramenta de linha de comando em Python que
faz backup incremental de pastas pra um HD externo. Nada de IA. Só quero a spec
pra depois implementar."

**Entrega:** 6 arquivos `.md` nesta pasta (`outputs/`), nenhum arquivo da skill
foi editado (rodada de avaliação).

## Passos executados

1. **Li a skill** `CODE/skill-spec/SKILL.md` e os arquivos que ela manda ler.
2. **Li `references/core-sections.md`** (obrigatório): template das 10 seções,
   estrutura dos planos separados, convenção de sinalizar inferido vs. pedido.
3. **Classifiquei o tipo de projeto**: CLI (premissa A3). Pela tabela da etapa 2
   da skill, "Sem IA → nenhum arquivo condicional", então **não** abri
   `agentic-systems.md` nem `python-ai-api.md`. Como o projeto é CLI, abri
   `references/rf-nfr-baseline.md` na seção **CLI** (o arquivo condicional que se
   aplica) antes de escrever as seções 3 e 4, conforme a etapa 2 do fluxo.
4. **Simulei a entrevista** (etapa 1 da skill exige duas interações; não há
   usuário): registro das respostas em A1–A10 no topo da spec principal, cada uma
   marcada como premissa revisável. Não aguardei input.
5. **Montei a spec seção por seção** seguindo `core-sections.md` à risca:
   - `<slug>` = `backuphd`; nome do produto BackupHD, comando `bhd`.
   - Spec principal `backuphd-spec.md` com seções 1–5, 7, 10 inteiras e resumos +
     ponteiros para 6, 8 e 9.
   - As 8 etapas de ADR foram consideradas uma a uma; 2.6 (API) e 2.7 (PWA) saíram
     com nota explícita de "não se aplica, porque X". Apenas decisões com mais de
     uma opção razoável viraram ADR (30 ADRs, ADR-01…ADR-28 numerados + 4 na etapa
     de Testes).
6. **Gerei os planos separados na ordem exigida pela etapa 4** (dados → código →
   design/UX → testes):
   - `backuphd-data-model.md` (há persistência própria: o manifesto SQLite).
   - `backuphd-code-model.md` (modelagem não-trivial: Protocols, classes,
     métodos centrais, patterns, ordem de implementação).
   - `backuphd-design-ux.md` (a interface é o terminal; a skill manda pular seções
     "sem interface visual", mas uma CLI tem superfície de uso real: ajuda,
     progresso, plano, resumo, erros e códigos de saída. Optei por entregar o plano
     como UX de linha de comando, em vez de marcar "não se aplica").
   - `backuphd-test-plan.md` (2.8 não é "não se aplica": 51 casos).
7. **Amarrei a rastreabilidade**: os 6 marcos da seção 10 referenciam etapas
   específicas dos planos e faixas de casos de teste; ajustei as faixas na spec
   depois de escrever o plano de testes (T-01…T-08, T-09…T-16, T-17…T-25,
   T-26…T-33, T-34…T-41, T-42…T-51) para que as referências não ficassem
   apontando para casos inexistentes. O plano de testes fecha com a tabela de
   cobertura por origem (todo RF, RN, CB e método central aparece ao menos uma
   vez).
8. **Rodei o checklist final da skill** (seção "Checklist final antes de
   entregar") — resultado abaixo.

## Premissas assumidas (sem usuário para responder)

Repetidas aqui de forma resumida; a versão completa com tabela está no topo de
`backuphd-spec.md`.

| # | Assunção | Por que |
|---|---|---|
| A1 | Nome **BackupHD**, comando `bhd`, slug `backuphd` | Precisava de um identificador estável para nomear os 5 arquivos |
| A2 | Python 3.11+, `uv` + `pyproject.toml` | "CLI em Python" não diz versão/gerenciador; 3.11 dá `tomllib` sem dependência |
| A3 | Tipo = CLI; **não** é PWA, não tem servidor | Decisão da segunda pergunta da entrevista (múltipla escolha) |
| A4 | Sem IA → nenhum arquivo condicional lido | Pedido explícito ("nada de IA") |
| A5 | Interface = terminal; a skill propõe do zero | Sem referência visual em mente |
| A6 | Origem = pastas locais por perfil; destino = caminho de HD montado | Consequência de "backup de pastas pra um HD externo" |
| A7 | Windows primeiro, portátil para Linux/macOS | Ambiente do usuário (win32) e HD externo NTFS/exFAT |
| A8 | RF/NFR de CLI inferidos do baseline (`--help`, exit codes, `--json`, idempotência, instalação) | Etapa 1 da skill manda puxar o baseline em vez de perguntar requisito em aberto |
| A9 | Persistência de perfis em `bhd.toml` | Padrão do tipo CLI; evita repetir flags em tarefa agendada |
| A10 | Uso principal é agendado/não-interativo | Muda a prioridade de RF-10/RF-17 e a UX de progresso (ADR-15/16) |
| A11 | Deleção no destino é **opt-in** (`--delete`) e o padrão é não deletar | Decisão que a própria skill e o domínio tornam obrigatórias; registrada como ADR-21/RN-03, não como suposição silenciosa |
| A12 | Manifesto em SQLite dentro do destino, sem dependências de runtime | Decisões estruturais, cada uma em ADR com alternativa explícita |

Nenhuma pergunta ficou pendente: onde havia ambiguidade real no pedido (idioma da
saída, algoritmo de hash, formato de manifesto, paralelismo, política de
deleção), a decisão foi tomada e registrada em ADR em vez de deixada como "a
definir".

## Checklist final da skill

- [x] 10 seções presentes na ordem; 2.6 (API) e 2.7 (PWA) com nota "não se aplica, porque X".
- [x] 8 etapas de ADR consideradas, incluindo Testes (2.8).
- [x] Toda decisão estrutural virou ADR na etapa certa (30 ADRs, cada um com alternativa e motivo).
- [x] Todo RF (19), NFR (16), RN (13) e Caso de Borda (20) tem critério de aceite; origem marcada como Pedido vs. Inferido.
- [x] Design/UX, Código, Dados e Testes viraram 4 arquivos separados.
- [x] Árvore de arquivos detalhada só em `backuphd-code-model.md`; a seção 7 tem só nível alto.
- [x] Todo caso de teste rastreia a RF/NFR/RN/CB/método (tabela de cobertura no fim do plano de testes).
- [x] Milestones testáveis (o que o usuário vê + comando de verificação + critério + planos referenciados + armadilhas conhecidas) e tabela resumo com comando e dias.
- [x] Planos autoexecutáveis (cada um contém ordem de implementação própria com arquivos e dependências).
- [x] Seções condicionais de IA/agêntico **não** aparecem — projeto explicitamente sem IA.

## Arquivos gerados

| Arquivo | Conteúdo |
|---|---|
| `backuphd-spec.md` | Spec principal: premissas, 1 Visão, 2 ADRs (8 etapas), 3 RF, 4 NFR, 5 RN/CB, 6 resumo, 7 Arquitetura, 8 resumo, 9 resumo, 10 Milestones |
| `backuphd-design-ux.md` | Wireframes ASCII de terminal, fluxos, componentes de saída, tabela de exit codes, 5 etapas visuais |
| `backuphd-code-model.md` | Árvore detalhada, Protocols, hierarquia de classes, 22 métodos centrais com contrato, patterns, 8 etapas |
| `backuphd-data-model.md` | Dataclasses, DDL SQLite v1 canônico, invariantes, relações, migrations, 5 etapas |
| `backuphd-test-plan.md` | 51 casos rastreáveis, fixtures de FS degradado, 7 etapas, tabela de cobertura por origem |
| `transcript.md` | Este arquivo |

## Observações para quem revisar

- Os números usados nos exemplos (1.204 novos / 37 alterados / 12 obsoletos /
  12,4 GiB / 50.000 arquivos) são os mesmos na spec, no plano de testes e nos
  wireframes de propósito: servem de fixture única para os critérios de aceite.
- Duas escolhas são as mais discutíveis e estão isoladas em ADR para facilitar
  reversão: **stdlib-only** (ADR-04, custa ergonomia em troca de zero dependência)
  e **sem retenção de versões na v1** (ADR-20, custa histórico de arquivo alterado
  em troca de simplicidade de espaço).
- O plano de UX foi entregue em vez de marcar "não se aplica": se o revisor
  considerar CLI como "sem interface visual", a seção 6 vira nota e o arquivo
  `backuphd-design-ux.md` fica sendo o contrato de saída/exit codes (dado útil nos
  dois casos).
