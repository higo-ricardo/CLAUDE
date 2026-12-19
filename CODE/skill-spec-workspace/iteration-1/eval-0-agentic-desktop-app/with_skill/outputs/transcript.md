# Transcript — execução da skill `skill-spec`

## Tarefa recebida
"Quero montar um app desktop em Python (Flet) que ajuda freelancers a acompanhar
propostas. Ele usa agentes de IA pra ler e-mails e resumir threads por cliente, e
guarda tudo num banco local. Antes de eu começar a codar, me ajuda a fechar a
arquitetura e o plano."

## Passos executados

1. **Leitura da skill e referências.** Li `SKILL.md`, `references/core-sections.md`
   (obrigatório) e, por o projeto ser **desktop + agêntico**, as referências
   condicionais `references/agentic-systems.md` (framework de agentes) e a seção
   Desktop de `references/rf-nfr-baseline.md` (baseline de RF/NFR).
2. **Entrevista em lote (simulada).** A skill exige até 2 interações de
   entrevista; sem usuário interativo, **assumi as respostas** com base no pedido
   e registrei todas as premissas explicitamente no topo de `propostaflow-spec.md`,
   como manda a convenção de sinalizar "inferido vs. pedido".
3. **Classificação do projeto.** Desktop (Flet) + sistema agêntico → etapas de ADR
   aplicáveis: 2.6 API e 2.7 PWA marcadas "não se aplica"; 2.5 Backend recebeu os
   ADRs de orquestração agêntica.
4. **Spec principal** (`propostaflow-spec.md`): Sumário + título/abertura +
   seções 1-5, 7 e 10 por inteiro, com resumo/ponteiro para 6, 8 e 9. ADRs
   distribuídos nas 8 etapas fixas.
5. **Planos separados, na ordem exigida** (dados → código → design/UX → testes):
   - `propostaflow-data-model.md` (persistência própria SQLite → seção 9).
   - `propostaflow-code-model.md` (modelagem não-trivial → seção 8; árvore
     detalhada **só** aqui, PEP 8 + SOLID/DIP/ISP).
   - `propostaflow-design-ux.md` (há interface visual → seção 6).
   - `propostaflow-test-plan.md` (etapa 2.8 aplicável).
6. **Alinhamento de rastreabilidade.** IDs de caso de teste do plano (T-01..T-26)
   referenciados nos marcos da seção 10. Todos os 10 Casos de Borda da seção 5 e
   todos os métodos centrais não-triviais têm teste correspondente.

## Premissas assumidas (por não haver usuário para responder)

- Nome do projeto: **PropostaFlow** (provisório).
- Tipo: **desktop + agêntico** (não é PWA).
- IA: **agêntica**, framework **OpenAI Agents SDK**, com client de provedor
  isolado e compatibilidade multi-provedor.
- Interface visual: proposta **do zero** em Material 3 (padrão do Flet).
- Banco: **SQLite** local; migrations com Alembic/SQLModel.
- SO alvo: **Windows** primário; macOS/Linux secundários.
- E-mail: **IMAP** genérico (Gmail API fora da v1).
- Empacotamento: **PyInstaller**.
- Idioma: português.

## Checklist final da skill (verificação)

- [x] 10 seções presentes, na ordem; 2.6/2.7 marcadas "não se aplica, porque X".
- [x] 8 etapas de ADR consideradas.
- [x] Decisões de arquitetura relevantes viraram ADR (ADR-1..ADR-18).
- [x] Todo RF/NFR/Regra/Caso de Borda com critério de aceite e origem (P/I) marcada.
- [x] Design/UX, Código, Dados e Testes em arquivos separados.
- [x] Árvore detalhada só em `propostaflow-code-model.md`; seção 7 em nível alto.
- [x] Todo caso de teste rastreia a RF/NFR/Regra/Caso de Borda/método.
- [x] Milestones testáveis (o que o usuário vê + comando + critério) e referenciando planos.
- [x] Planos autoexecutáveis (implementáveis lendo só o arquivo).
- [x] Seções condicionais (agêntica) usadas porque há necessidade real; API/PWA corretamente puladas.

## Arquivos entregues
- `propostaflow-spec.md`
- `propostaflow-data-model.md`
- `propostaflow-code-model.md`
- `propostaflow-design-ux.md`
- `propostaflow-test-plan.md`
- `transcript.md` (este)
