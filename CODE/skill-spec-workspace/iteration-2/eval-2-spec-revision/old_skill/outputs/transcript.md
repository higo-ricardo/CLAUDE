# Transcript — Revisão de spec (mudança de RN-01: limite por arquivos → por espaço)

Skill aplicada: `skill-spec` (§5 Revisão de spec existente).
Idioma: português (idioma da conversa e do documento original).
Interações com o usuário: nenhuma (subagente sem usuário interativo) — premissas registradas abaixo.

## 1. Passos executados

1. Li o `SKILL.md` e os arquivos de referência que ele manda abrir:
   - `references/core-sections.md` (template fixo das 10 seções + convenção de sinalizar inferido).
   - `references/rf-nfr-baseline.md` (baseline do tipo **CLI**).
   - `references/agentic-systems.md` e `python-ai-api.md` **não** lidos: não há IA no projeto (CLI de cópia de arquivos), então o arquivo condicional não se aplica.
2. Li a spec existente `backup-tool-spec.md` e mapeei o que existe vs. o que muda.
3. Apliquei o fluxo da §5: **não reescrevi do zero** — preservei todo o conteúdo correto e alterei apenas a(s) seção(ões) cuja fonte mudou.
4. Localizei a seção-fonte da mudança: **§5 Regras de Negócio / Casos de Borda** (RN-01). Propaguei só o que a mudança realmente toca:

   | Seção | Mudou? | Por quê |
   |---|---|---|
   | §5 Regras de Negócio | **Sim** | RN-01 é literalmente a regra alterada; adicionei RN-02 (medição) por consequência direta de "por espaço". |
   | §5 Casos de Borda | **Sim** | Limite por espaço cria bordas novas (arquivo > limite, igualdade, disco cheio). |
   | §10 Marco 1 (critério de aceite) | **Sim (1 bullet)** | Rastreabilidade: a regra alterada precisa de marco verificável. |
   | §1, §2, §3, §4, §6, §7, §8, §9 | Não | Não são tocadas pela mudança; mantidas verbatim. |
5. Gravei o arquivo revisado (`backup-tool-spec.md`) na pasta de saída.

## 2. Diff proposto (antes → depois)

### §5 — tabela de Regras de Negócio

**ANTES**

```
| Regra | Descrição |
|---|---|
| **RN-01** | Um backup processa no máximo 5000 arquivos; acima disso, aborta e pede para o usuário subdividir |
```

**DEPOIS**

```
| Regra | Descrição | Critério de aceite |
|---|---|---|
| **RN-01** | Um backup copia no máximo 100 GB de dados por execução — o limite é de espaço usado (soma dos tamanhos dos arquivos a copiar), não de número de arquivos. Acima disso, aborta e pede para o usuário subdividir a origem. | Origem com total a copiar de 120 GB: a execução aborta com exit code dedicado e mensagem sugerindo subdivisão, sem copiar nenhum arquivo. |
| **RN-02** | O limite é medido pela soma dos tamanhos lógicos dos arquivos a copiar, verificado antes de iniciar qualquer escrita no destino (não pelo espaço livre do destino). | Com total ≤ 100 GB nenhuma mensagem de limite é emitida e a cópia prossegue; com total > 100 GB nenhuma escrita ocorre antes do aborto. |
```

> Observação de formato: acrescentei a coluna **Critério de aceite** à tabela de Regras para atender ao checklist da skill ("todo RF/NFR/Regra/Caso de Borda tem critério de aceite"). Como a tabela só tinha RN-01, a coluna nova ficou 100% preenchida. É a única alteração de formato; todas as demais tabelas foram mantidas como estavam para não descartar/reescrever conteúdo correto.

### §5 — Casos de Borda (linhas adicionadas; a linha original foi mantida)

```
| Arquivo alterado durante a cópia | A cópia atual falha e é registrada em erros; a execução continua nos demais arquivos |   ← MANTIDA
| Total a copiar exatamente igual ao limite (100 GB) | Prossegue normalmente — o limite é inclusivo (≤ 100 GB) |                       ← NOVA
| Um único arquivo maior que o limite total | Aborta como na RN-01, aponta o arquivo responsável e não o copia parcialmente |          ← NOVA
| Espaço livre do destino acaba durante a cópia | A cópia para, o arquivo corrente vai para "erros" e o resumo indica espaço insuficiente; o índice permanece consistente |  ← NOVA
```

### §10 — Marco 1, Critério de aceite

**ANTES**

```
- Segunda execução sem mudanças copia 0 arquivos
```

**DEPOIS**

```
- Segunda execução sem mudanças copia 0 arquivos
- Total a copiar acima do limite aborta sem copiar arquivos (RN-01)   ← NOVA (rastreia a RN-01 alterada)
```

## 3. Premissas assumidas (não havia usuário interativo)

A regra mudou de **contagem de arquivos** para **espaço usado**, mas o valor concreto e a semântica de "espaço usado" não vieram na mensagem. Assumi o seguinte — tudo sinalizado na spec como **inferido** e a confirmar:

1. **Valor do limite = 100 GB** (o número antigo era 5.000 arquivos; mantive a ideia de "teto por execução" com um valor plausível). É o item nº 1 a confirmar com o cliente.
2. **"Espaço usado" = soma dos tamanhos lógicos dos arquivos a copiar naquela execução** (tamanho a copiar), e **não**: (a) espaço total já ocupado no destino, nem (b) espaço livre restante no destino. Isso preserva a intenção do RF-01 (copia só o que mudou) e o sentido de "limite de backup por execução".
3. **Limite inclusivo**: total ≤ 100 GB passa; acima aborta.
4. **Verificação antes de copiar**: o total é somado e comparado ao limite antes de qualquer escrita no destino (aborto "limpo", sem cópia parcial). É a leitura que casa com o comportamento antigo ("aborta e pede para subdividir").
5. **Sem novo flag de CLI**: não introduzi `--max-size`/afins (seria inventar requisito). Se o cliente quiser limite configurável, vira RF/NFR novo — registrado como follow-up abaixo.

## 4. Ambiguidade em aberto (decisão que precisa do cliente)

A frase "limite de backup é por espaço usado" admite 3 leituras distintas:

- **A (assumida):** teto de quantos bytes o backup copia por execução.
- **B:** teto de quanto já está ocupado no destino (limita o tamanho acumulado dos backups no HD).
- **C:** teto mínimo de espaço livre no destino (não encher o HD).

Assumi **A** por ser a tradução direta do comportamento antigo (limite da execução). **B** e **C** também são bordas reais de um backup; se a intenção for uma delas, a RN-01 muda de novo e pode virar RN adicional. Sinalizado na spec e aqui.

## 5. Impacto em planos separados (rastreabilidade §5)

A skill manda regravar **só** o arquivo cuja seção-fonte mudou, e **nunca** reescrever um plano que a mudança não toca. Os planos separados referenciados na spec **não foram fornecidos** nesta tarefa (só a spec principal existe no input), então **não os reescrevi** — fazer isso seria fabricar conteúdo que não vi. Efeito a aplicar quando os planos estiverem disponíveis:

- **`backup-incremental-test-plan.md` — TOCADO (por rastreamento).** A mudança na §5 regrava o plano de testes. Casos que precisam existir/atualizar:
  - Caso para **RN-01**: execução com total > limite aborta sem copiar arquivos (substitui o caso de teste do antigo "> 5000 arquivos").
  - Caso para **RN-02**: nenhuma escrita no destino antes da checagem de limite.
  - Casos para as **3 novas linhas de Caso de Borda** (igualdade no limite, arquivo único > limite, disco cheio no destino). Cada linha da §5 deve ter ≥ 1 caso (regra da própria skill).
- **`backup-incremental-code-model.md` — PROVAVELMENTE TOCADO (não verificado).** A validação de limite deixa de ser uma contagem de arquivos e passa a ser uma soma de tamanhos; se houver um método de validação de limite, sua assinatura/contrato muda. **Não reescrevi** porque o arquivo não foi fornecido e não posso confirmar se o método mudou. Revisar antes de codar.
- **`backup-incremental-data-model.md` — A VERIFICAR (não verificado).** Se o índice SQLite não armazenar o tamanho do arquivo, a soma do espaço a copiar não é calculável a partir do índice (dependeria de reescanear o tamanho). Não reescrevi por falta do arquivo; **verificar se já existe coluna de tamanho**.

## 6. Follow-ups sugeridos (não implementados)

- Confirmar o valor de 100 GB e a semântica A/B/C de "espaço usado" (§3 e §4).
- Definir o **exit code dedicado** usado pela RN-01 (o baseline de CLI pede códigos distintos por classe de erro).
- Avaliar limite configurável por flag (modo não-interativo/CI) como RF novo, se desejado.
- Regenerar `backup-incremental-test-plan.md` e revisar `code-model`/`data-model` conforme §5 acima.

## 7. Checklist final da skill (aplicado ao que foi entregue)

- [x] As 10 seções presentes, na ordem — nenhuma pulada sem nota "não se aplica, porque X".
- [x] As 8 etapas de ADR consideradas (Frontend/API/PWA marcadas "não se aplica").
- [x] Decisões de arquitetura relevantes já registradas como ADR (nenhuma decisão nova de arquitetura foi criada pela mudança).
- [x] Toda Regra/Caso de Borda com critério de aceite; inferido vs. pedido marcado (§5 + nota).
- [x] Planos aplicáveis viraram/continuam arquivo separado — **pendente** porque não foram fornecidos (registrado na §5 deste transcript, sem fabricar).
- [x] Árvore detalhada só em `<slug>-code-model.md` — §7 mantida só em nível alto.
- [x] Rastreabilidade: RN-01 → Casos de Borda → critério do Marco 1.
- [x] Milestone testável (comando de verificação + critério) e referenciando os planos.
- [x] Nenhuma seção condicional de IA sem necessidade (não há IA neste projeto).
