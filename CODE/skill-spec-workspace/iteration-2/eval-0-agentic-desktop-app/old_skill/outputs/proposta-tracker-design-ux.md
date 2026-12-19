# Design e UX — Proposta Tracker

Sistema visual proposto do zero (assumido: o usuário não trouxe referência —
premissa A6). Ferramenta de trabalho desktop, densidade moderada, tema
claro/escuro pelo SO. Layout de **janela única** com navegação lateral e
conteúdo que alterna entre "lista/painel" e "detalhe". O sinal visual mais
forte é a **cor de status** da proposta; o resto é neutro para não competir
com os dados.

## Tokens de design (base)

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `cor.fundo` | `#F7F8FA` | `#1B1D21` | fundo da janela |
| `cor.superficie` | `#FFFFFF` | `#24272C` | cartões, painéis |
| `cor.texto` | `#1B1D21` | `#ECEDEF` | texto principal (contraste AA) |
| `cor.texto.suave` | `#5B6270` | `#A6ACB8` | rótulos secundários |
| `cor.borda` | `#E2E5EA` | `#33373D` | divisórias |
| `cor.status.nova` | `#3B82F6` | idem | azul |
| `cor.status.negociacao` | `#F59E0B` | idem | âmbar |
| `cor.status.aguardando` | `#8B5CF6` | idem | roxo |
| `cor.status.aceita` | `#10B981` | idem | verde |
| `cor.status.recusada` | `#EF4444` | idem | vermelho |
| `cor.status.arquivada` | `#6B7280` | idem | cinza |
| `espaco.` | 4 / 8 / 12 / 16 / 24 | — | escala de espaçamento |
| `tipo.h1/h2/corpo/caption` | 20 / 16 / 14 / 12 px | — | tipografia |

---

## Wireframes

### Tela: Onboarding (assistente de 1º uso)

```
┌───────────────────────────────────────────────┐
│  Proposta Tracker                    [ • • ③ ]│  ← passos 1/2/3
├───────────────────────────────────────────────┤
│                                               │
│   Passo 1 de 3 — Conectar seu e-mail          │
│                                               │
│   Servidor        [ imap.gmail.com        ▾ ] │
│   Usuário         [ voce@exemplo.com        ] │
│   Senha de app    [ ••••••••••••           ] │
│                                               │
│   [ Testar conexão ]   ✓ Conexão ok           │
│                                               │
│                       [ Pular por agora ]     │
│                       [ Continuar → ]         │
└───────────────────────────────────────────────┘
```

### Tela: Funil de propostas (tela inicial)

```
┌───────────┬───────────────────────────────────────────────┐
│ ▣ Proposta│  Funil                    [ Sincronizar agora ]│
│   Tracker │  Em negociação: R$ 18.400 · 6 propostas abertas│
│           │  [ Todos ▾ ] [ Cliente ▾ ]   🔎 [ buscar...    ]│
│ ▸ Funil   ├───────────────────────────────────────────────┤
│   Clientes│ ┌ Nova (2) ─────┐ ┌ Em negociação (3) ─┐ ...   │
│   Diagnós.│ │ ● Logo redesign│ │ ● Landing page      │      │
│   Ajustes │ │ R$ 4.000 · hoje│ │ R$ 6.500 · 2d ● IA  │      │
│           │ │ ▸ Ver          │ │ ▸ Ver               │      │
│           │ └───────────────┘ └─────────────────────┘      │
│ ⓘ última  │                                               │
│   sync 2h │  ⚠ 1 proposta parada há 16 dias  [ ver ]      │
└───────────┴───────────────────────────────────────────────┘
```

### Tela: Detalhe da proposta (painel direito)

```
┌───────────────────────────────────────────────┬──────────────┐
│  ← Voltar            Proposta: Landing page    │  Cliente      │
│  Cliente: Studio Alfa        [ ● em negociação]│  Studio Alfa  │
│  Valor: R$ 6.500              confiança 0.72   │  alfa.com     │
│───────────────────────────────────────────────│──────────────│
│  Resumo (IA)                         v2  ⟳     │  Próxima ação │
│  Cliente pediu ajuste no escopo e prazo de     │  Enviar        │
│  2 semanas; aguarda confirmação do valor.      │  orçamento    │
│  • Pediu redução de 20% no valor               │  revisado     │
│  • Prazo 2 semanas                             │               │
│───────────────────────────────────────────────│  Notas         │
│  Linha do tempo                                │  [ + nota     ]│
│  16/10  em negociação   ← IA      (0.72)       │  • ligar ter  │
│  12/10  nova            ← humano  (criada)     │               │
│───────────────────────────────────────────────│  [ Reatribuir ]│
│  Thread: 7 mensagens · últ. 3h   [ ver thread ]│  [ Mudar status]│
└───────────────────────────────────────────────┴──────────────┘
```

### Tela: Clientes

```
┌───────────────────────────────────────────────────────────┐
│  Clientes                        🔎 [ buscar... ] [+ novo] │
├───────────────────────────────────────────────────────────┤
│  Studio Alfa        alfa.com        3 propostas · 12 thread│
│  Maria Design       mariad.com      1 proposta  · 4 thread │
│  ⚠ Conflito: 2 clientes usam "@grupo.com"  [ revisar ]     │
└───────────────────────────────────────────────────────────┘
```

### Tela: Diagnóstico

```
┌───────────────────────────────────────────────────────────┐
│  Diagnóstico            Atualizar ⟳                        │
│  Última sync: 16/10 14:02 · 34 novas · 0 erros             │
│───────────────────────────────────────────────────────────│
│  Execuções de agente                                       │
│   #   Thread            Agente final  Turnos  Tokens  Cust │
│  128  Landing page      Analista      4       3.2k    $0.01│
│  127  Logo redesign     Triagem(→Ana) 1       0.9k    $0.00│
│───────────────────────────────────────────────────────────│
│  Erros recentes                                            │
│  14:03  429 rate limit (retry ok)                          │
│  Caminho dos dados: %APPDATA%\PropostaTracker\...          │
└───────────────────────────────────────────────────────────┘
```

### Estados: vazio, carregando, erro

```
VAZIO (sem sync)            CARREGANDO (sync/análise)     ERRO
┌───────────────────┐      ┌───────────────────────┐     ┌────────────────┐
│    (ícone caixa)  │      │ Analisando thread...   │     │ ⚠ Falha na      │
│  Nada sincronizado│      │ [██████░░░░] 12/40     │     │   conexão        │
│  Conecte um e-mail│      │ (a janela responde)    │     │ [ Tentar de novo]│
│  [ Sincronizar ]  │      │                        │     │ [ Reconfigurar ] │
└───────────────────┘      └───────────────────────┘     └────────────────┘
```

---

## Fluxos de Usuário (User Flows)

### Fluxo: Primeiro uso

1. Usuário abre o app → **Onboarding, passo 1** (conectar e-mail).
2. Preenche credenciais → clica "Testar conexão" → sucesso muda o chip para "✓ Conexão ok" e habilita "Continuar".
3. Passo 2: informa chave da API de IA → validação → **passo 3**.
4. Passo 3: "Sincronizar agora" (com barra de progresso) **ou** "Explorar com dados de exemplo".
5. Ao concluir → **Funil** com dados (reais ou de exemplo rotulados).

### Fluxo: Acompanhar propostas no dia a dia

1. Abre o app → **Funil** já carregado do SQLite (funciona offline).
2. Clica "Sincronizar agora" → barra de progresso; UI segue responsiva.
3. Cartões novos/variados aparecem; propostas reanalisadas ganham selo "IA" e revisão.
4. Clica um cartão → **Detalhe** com resumo, status, próxima ação e linha do tempo.
5. Confirma ou corrige o status → **linha do tempo** ganha evento humano.
6. Volta ao funil → contadores atualizados.

### Fluxo: Corrigir vínculo errado

1. No **Detalhe** ou em **Clientes**, clica "Reatribuir" → seletor de cliente/proposta.
2. Escolhe o cliente correto → confirma → `origem_vinculo = humano`.
3. A linha do tempo registra a reatribuição; a próxima análise não sobrescreve (mostra só sugestão).

### Fluxo: Investigar problema

1. Algo não aparece → abre **Diagnóstico**.
2. Vê última sync, execuções (turnos/tokens/custo) e erros recentes.
3. Se credencial expirou → "Reconfigurar" leva ao **Onboarding** reaberto no passo certo.

---

## Componentes e Widgets

| Componente | Props/Estado | Comportamento |
|---|---|---|
| `CartaoProposta` | `proposta`, `on_abrir` | Cor por status; selo "IA" quando `origem_status=ia`; selo "revisar" quando `confianca<0.6`; clique abre detalhe |
| `IndicadorStatus` | `status`, `confianca` | Pílula colorida conforme token de status; ponto de alerta se baixa confiança |
| `BarraProgressoSync` | `atual`, `total`, `rotulo` | Progresso determinístico; aparece só em operação longa; nunca bloqueia a janela (ADR-16) |
| `EstadoVazio` | `titulo`, `descricao`, `acao` | Ícone + texto + botão primário; usado quando não há dados |
| `DialogoErro` | `tipo` (transitório/definitivo), `mensagem`, `acoes` | Transitório: "Tentar de novo"; definitivo: mensagem acionável + link de reconfiguração |
| `FilaUi` | `enfileirar(evento)`, `consumir()` | Ponte thread→UI; a UI faz polling no event loop e chama `page.update()` |
| `EstadoApp` | `tela_atual`, `filtro`, `proposta_aberta`, `snackbar` | Estado único da UI; mudanças disparam redesenho |
| `SeletorCliente` | `clientes`, `selecionado`, `on_confirmar` | Usado na reatribuição; desabilita confirmação sem seleção |

---

## Etapas de Implementação Visual

### Etapa 1 — Shell da aplicação e onboarding

**O que o usuário vê:** a janela abre no assistente de 1º uso, com passos,
validação de conexão e a opção de explorar dados de exemplo; tema claro/escuro
segue o SO.
**Critério de aceite:**
- A janela abre < 2 s sem rede e aplica o tema do SO.
- O assistente mostra erro específico (auth/rede/TLS) e não avança nesse caso.
- "Explorar com dados de exemplo" leva ao funil com 3 cartões rotulados "exemplo".
- Navegação lateral (Funil/Clientes/Diagnóstico/Configurações) visível e clicável.

**Arquivos:** `ui/app.py`, `ui/estado.py`, `ui/tokens.py`, `ui/fila_ui.py`, `ui/telas/onboarding.py`, `ui/componentes/estado_vazio.py`, `ui/componentes/dialogo_erro.py`.

### Etapa 2 — Sincronização visível

**O que o usuário vê:** ao clicar "Sincronizar agora", a barra de progresso
avança (ex.: 12/40) e a janela continua respondendo; ao fim, a aba Clientes
lista as threads agrupadas.
**Critério de aceite:**
- A janela responde (rolar/clicar) durante o sync.
- A barra mostra contagem real e some ao concluir.
- Erro de rede mostra `DialogoErro` transitório com "Tentar de novo", sem travar a UI.

**Arquivos:** `ui/componentes/barra_progresso_sync.py`, `ui/telas/clientes.py`, ajustes em `ui/app.py`.

### Etapa 3 — Funil, detalhe e correção

**O que o usuário vê:** a tela Funil mostra cartões por status com valor em
negociação no topo; abrir um cartão mostra resumo (selo IA), próxima ação e
linha do tempo; reatribuir e mudar status funcionam em poucos cliques.
**Critério de aceite:**
- Cartões coloridos por status e selo "revisar" para confiança < 0.6.
- Filtro por status/cliente atualiza a lista e os contadores.
- Linha do tempo distingue IA de humano.
- Reatribuir conclui em ≤ 3 cliques e sobrevive a reabrir o app.

**Arquivos:** `ui/telas/funil.py`, `ui/telas/proposta_detalhe.py`, `ui/componentes/cartao_proposta.py`, `ui/componentes/indicador_status.py`.

### Etapa 4 — Notas, busca, exportação e diagnóstico

**O que o usuário vê:** adiciona nota a uma proposta, busca por termo do
resumo, exporta a lista filtrada (CSV/Markdown) e vê custo/tokens por execução
no diagnóstico.
**Critério de aceite:**
- Nota aparece imediatamente e persiste após reabrir.
- Busca por termo do resumo acha a proposta.
- Exportação não contém nenhum segredo e tem uma linha por proposta filtrada.
- Diagnóstico lista execuções com agente final, turnos, tokens e custo.

**Arquivos:** `ui/telas/diagnostico.py`, `ui/telas/configuracoes.py`, ajustes em `ui/app.py`.
