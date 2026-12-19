# Design e UX — PropostaFlow

Estilo **Material 3** nativo do Flet, tom sóbrio de ferramenta de trabalho.
Layout mestre: `NavigationRail` fixa à esquerda (Propostas / Clientes /
Follow-ups / Config) + área de conteúdo. Telas de listagem usam master-detail
(lista à esquerda, detalhe à direita) para caber em janela de desktop. Cores de
destaque: vermelho/âmbar para prazo vencido, verde para proposta aceita, cinza
para rascunho. Toda função essencial acessível por clique/teclado — hover só
enriquece, nunca é o único caminho.

Plano autoexecutável: quem implementa lê só este arquivo e constrói as telas.

---

## Wireframes

### Tela: Shell principal (com NavigationRail)

```
┌──────────────────────────────────────────────────────────────┐
│ PropostaFlow                                      [─ □ ×]      │
├──────┬───────────────────────────────────────────────────────┤
│ ≡    │  Propostas                                  [+ Nova]   │
│      │ ┌─ Buscar… ─────────────┐ [status ▾]                  │
│ [Pro]│ ├───────────────────────────────────────────────────┐  │
│  pos │ │ Empresa X · Landing     │ em negociação  R$ 8.000  │  │
│ [Cli]│ │ Empresa Y · E-commerce  │ enviada        R$ 12.000 │  │
│ [Fol]│ │ Empresa Z · Consultoria │ aceita         R$ 3.500  │  │
│ [Con]│ └───────────────────────────────────────────────────┘  │
│      │                                                        │
└──────┴───────────────────────────────────────────────────────┘
```

### Tela: Detalhe da Proposta (com Threads e Resumo de IA)

```
┌──────────────────────────────────────────────────────────────┐
│ ← Empresa X · Landing Page        [em negociação]  [Editar]  │
├────────────────────────────┬─────────────────────────────────┤
│ Valor  R$ 8.000 (BRL)      │  Threads do cliente             │
│ Enviada 02/10  Prazo 20/10 │  ┌───────────────────────────┐  │
│                            │  │ Resumo (IA)   há 2 min     │  │
│ Status: rascunho→enviada→  │  │ "Cliente pediu ajuste no   │  │
│ negociação→{aceita,recusada│  │  escopo; aguarda 2ª versão │  │
│                            │  │  até 20/10."               │  │
│ Pendências:                │  │ [Regenerar]  ⓘ gpt-4o-mini │  │
│  • Enviar 2ª versão 20/10  │  └───────────────────────────┘  │
│                            │  • Re: Proposta landing (12 msgs)│
└────────────────────────────┴─────────────────────────────────┘
```

### Tela: Follow-ups

```
┌──────────────────────────────────────────────────────────────┐
│ Follow-ups              [Todos ▾] [por cliente ▾]            │
├──────────────────────────────────────────────────────────────┤
│ ⚠ VENCIDO  Enviar 2ª versão — Empresa X            18/10      │
│   Hoje     Cobrar retorno — Empresa Y              21/10      │
│   21/10    Enviar proposta — Empresa Z             25/10      │
│                                                              │
│ Sugestões da IA (revisar)  [Confirmar] [Descartar]           │
│  • "mencionar desconto até sexta" — Empresa Y                │
└──────────────────────────────────────────────────────────────┘
```

### Tela: Configurações

```
┌──────────────────────────────────────────────────────────────┐
│ Configurações                                                │
├──────────────────────────────────────────────────────────────┤
│ E-mail (IMAP)                                                │
│   Host [imap.gmail.com]  Porta [993]                         │
│   Usuário [eu@ex.com]    Senha de app [••••••] [Testar]      │
│   Pastas: [x] INBOX  [ ] Sent                                │
│                                                              │
│ IA                                                           │
│   [x] Habilitar resumo por IA   Provedor [OpenAI ▾]          │
│   API key [••••••]   Modelo [gpt-4o-mini]  [Testar]          │
│   ⓘ Trechos de e-mail serão enviados ao provedor escolhido.  │
└──────────────────────────────────────────────────────────────┘
```

### Tela: Onboarding (primeira execução)

```
┌──────────────────────────────────────────────────────────────┐
│  1 de 3                                                       │
│  Bem-vindo ao PropostaFlow                                   │
│  Acompanhe propostas e resumos de e-mail num lugar só.        │
│                                          [Continuar]          │
├──────────────────────────────────────────────────────────────┤
│  2 de 3                                                       │
│  Conecte seu e-mail (IMAP)                                    │
│  Host/Usuário/Senha de app                        [Testar]    │
│  [Pular por agora]                            [Continuar]     │
├──────────────────────────────────────────────────────────────┤
│  3 de 3                                                       │
│  Habilite os resumos por IA                                   │
│  API key [••••••]                               [Testar]      │
│  [Usar sem IA]                                 [Concluir]     │
└──────────────────────────────────────────────────────────────┘
```

---

## Fluxos de Usuário (User Flows)

### Fluxo: Onboarding (primeira execução)
1. App detecta ausência de config → abre Onboarding passo 1 → "Continuar".
2. Passo 2 (IMAP): preencher e "Testar" → sucesso mostra ✓ e habilita "Continuar"; "Pular por agora" vai direto ao passo 3.
3. Passo 3 (IA): inserir API key e "Testar", ou "Usar sem IA" → marca IA desabilitada (RF-14).
4. "Concluir" → Config persistida → Shell principal com estado vazio ("Cadastre seu primeiro cliente").

### Fluxo: Cadastrar cliente e proposta
1. Rail → **Clientes** → "+ Novo" → preenche nome/e-mail → salva.
2. Rail → **Propostas** → "+ Nova" → escolhe cliente (obrigatório), título, valor, moeda → salva em `rascunho`.
3. Detalhe da proposta → botão de status avança conforme a máquina de estados (RN-02); transição inválida fica desabilitada com tooltip.

### Fluxo: Sincronizar e-mails e associar cliente
1. Rail → **Config** → "Testar" conexão OK.
2. Botão "Sincronizar" → spinner + botão desabilitado (RF-10) → ao terminar, snackbar "12 novas, 3 ignoradas".
3. Rail → **Threads**: as associadas mostram cliente; as demais em "Não atribuídas" com ação "Atribuir a cliente".

### Fluxo: Resumir uma thread
1. Abre uma thread → botão "Resumir" (desabilitado se IA off, com aviso — RF-14).
2. Spinner durante a execução agêntica; UI não trava (ADR-10).
3. Resumo aparece no card com modelo + horário (RF-13) e botão "Regenerar".
4. Se budget estourado → aviso "análise excedeu o limite, nada foi salvo" (RN-08).

### Fluxo: Revisar sugestões de IA
1. Card de resumo lista sugestões (cliente sugerido, ações/prazos).
2. Cada sugestão tem "Confirmar" / "Descartar" (RN-04) — nada é aplicado sem confirmação.
3. Confirmar ação → item entra em **Follow-ups** com prazo destacado.

---

## Componentes e Widgets

| Componente | Props/Estado | Comportamento |
|---|---|---|
| `NavigationRail` | `pagina_atual` | Alterna views; realça item ativo |
| `ListaPropostas` | `filtro: str`, `status: StatusProposta | None` | Filtra em memória; clique abre detalhe (RF-12) |
| `TabelaThreads` | `cliente_id`, `lista_threads` | Master-detail; badge de "Não atribuídas" |
| `CardResumoIA` | `resumo`, `modelo`, `gerado_em`, `sugestoes[]` | Botões Regenerar/Confirmar/Descartar; rodapé de auditoria (RF-13) |
| `StatusBadge` | `status: StatusProposta` | Cor por status; transições válidas habilitadas (RN-02) |
| `ListaFollowUps` | `filtro_cliente`, `itens[]` | Vencido = destaque âmbar/vermelho; ordena por `prazo` (RF-09) |
| `BannerIA` | `habilitada: bool` | Se off, explica e aponta Config (RF-14) |
| `SpinnerOverlay` | `visivel: bool`, `mensagem` | Bloqueia reentrada do botão sem travar a janela (RF-10) |
| `OnboardingWizard` | `passo: int` | 3 passos com "pular"; persiste ao concluir (ADR-1) |

---

## Etapas de Implementação Visual

### Etapa 1 — Shell + tema + navegação
**O que o usuário vê:** uma janela Material 3 com a rail de 4 itens; cada item abre uma página ainda com placeholder ("em breve").
**Critério de aceite:**
- Alternar entre as 4 abas funciona por clique e por teclado (Tab/Enter).
- Paleta e tipografia Material 3 aplicadas; janela redimensiona sem quebrar layout.
**Arquivos:** `ui/app.py`, `ui/theme.py`, `ui/componentes/__init__.py`

### Etapa 2 — Clientes e Propostas
**O que o usuário vê:** listas master-detail funcionais; "+ Nova/Nova" abre formulário; detalhe mostra status, valores, datas; busca e filtro de status operantes.
**Critério de aceite:**
- Formulário valida inline (nome obrigatório, cliente obrigatório na proposta) (RF-12).
- `StatusBadge` reflete a máquina de estados: opções inválidas desabilitadas (RN-02).
**Arquivos:** `ui/views/{clientes,propostas}.py`, `ui/componentes/{lista_propostas,status_badge}.py`

### Etapa 3 — Threads e e-mail
**O que o usuário vê:** botão "Sincronizar" na Config com estado de conexão; lista de threads com cliente; aba "Não atribuídas" com ação "Atribuir a cliente".
**Critério de aceite:**
- Durante o sync, `SpinnerOverlay` bloqueia o botão e a janela segue responsiva (RF-10).
- Falha de conexão exibe snackbar de erro legível (caso de borda) e nada é corrompido.
**Arquivos:** `ui/views/{threads,nao_atribuidas,config}.py`, `ui/componentes/tabela_threads.py`

### Etapa 4 — Resumo de IA e revisão de sugestões
**O que o usuário vê:** `CardResumoIA` com texto, modelo e horário, botão "Regenerar"; sugestões de cliente/ações com Confirmar/Descartar; `BannerIA` quando IA desabilitada.
**Critério de aceite:**
- Thread vazia não mostra botão de resumo habilitado (RN-03).
- Nenhuma sugestão altera dados sem "Confirmar" (RN-04); aviso claro em budget estourado (RN-08).
**Arquivos:** `ui/componentes/card_resumo_ia.py`, `ui/componentes/banner_ia.py`, `ui/views/threads.py`

### Etapa 5 — Follow-ups e onboarding
**O que o usuário vê:** lista de follow-ups ordenada por prazo com vencidos destacados e filtro por cliente; wizard de onboarding de 3 passos na primeira execução.
**Critério de aceite:**
- Vencido aparece destacado independente de fuso do sistema (caso de borda) (RF-09).
- "Pular" no IMAP e "Usar sem IA" levam ao shell funcional (RF-14, ADR-1).
**Arquivos:** `ui/views/{followups,onboarding}.py`, `ui/componentes/lista_followups.py`
