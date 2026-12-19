# Design e UX — Propostas Freelancer

Autoexecutável: quem implementa só este arquivo constrói as telas. Flet
(ADR-9): cada tela é uma `View`/`Control` reativa montada a partir de
`AppState`; a UI **nunca** importa `openai`/`openai_agents` — fala só com
`ServicoAnalise`. Estilo: utilitário e denso, tema escuro neutro, acento
único azul para ação, âmbar para "Em negociação", verde/vermelho só para
Ganha/Perdida. Texto de resumo com largura de leitura confortável.

---

## Wireframes

### Tela: Onboarding (assistente, 3 passos) — ADR-1

```
┌────────────────────────────────────────────────────────────┐
│  Propostas                                    [ tema ]      │
├────────────────────────────────────────────────────────────┤
│  (1) Conta de e-mail  (2) Chave de IA  (3) Primeira sync    │
│   ▲ passo atual destacado em azul                           │
│                                                            │
│   Passo 1 de 3 — Conectar e-mail                           │
│   Servidor [ imap.gmail.com         ] Porta [ 993 ]         │
│   Usuário  [ voce@exemplo.com       ]                       │
│   Senha    [ ••••••••••             ]  (guardada no cofre)  │
│                                                            │
│            [ Testar conexão ]        (resultado inline)     │
│                                     [ Voltar ]  [ Avançar ] │
└────────────────────────────────────────────────────────────┘
```

### Tela: Estado vazio (primeira execução) — ADR-2

```
┌────────────────────────────────────────────────────────────┐
│  Nenhum cliente ainda                                       │
│                                                            │
│   ①  Conecte sua conta de e-mail        →  [ Conectar ]     │
│   ②  Importe as threads                  (bloqueado)        │
│   ③  Analise com IA                      (bloqueado)        │
│                                                            │
│   "Analisar" fica desabilitado até existir conta conectada  │
└────────────────────────────────────────────────────────────┘
```

### Tela: Pipeline de propostas (principal)

```
┌───────────────┬────────────────────────────────────────────┐
│ ● Clientes    │  Propostas            [Buscar…] [Status ▾]  │
│ ● Propostas ◀ │ ┌────────────────────────────────────────┐ │
│ ○ Execuções   │ │ EmpresaX · Site institucional           │ │
│ ● Config      │ │ R$ 8.500 · prazo 12/11  ● Em negociação │ │
│               │ ├────────────────────────────────────────┤ │
│ [ Sincronizar]│ │ StudioY · Landing page                  │ │
│               │ │ R$ 3.200 · sem prazo    ● Enviada       │ │
│               │ ├────────────────────────────────────────┤ │
│               │ │ ClienteZ · Consultoria                  │ │
│               │ │ R$ 12.000 · prazo 30/11 ● Ganha         │ │
│               │ └────────────────────────────────────────┘ │
└───────────────┴────────────────────────────────────────────┘
```

### Tela: Cliente (threads + último resumo)

```
┌────────────────────────────────────────────────────────────┐
│  EmpresaX                                    [ Analisar ]    │
│  contato@empresaX.com · 3 threads · proposta R$ 8.500       │
├────────────────────────────────────────────────────────────┤
│  Threads                                                    │
│  ▸ Proposta site institucional   3 msg · 2 nov  (nova)      │
│    Re: valores                    5 msg · 28 out             │
│    Dúvida prazo                   2 msg · 20 out             │
├────────────────────────────────────────────────────────────┤
│  Último resumo (Proposta site institucional)                │
│  Cliente pediu desconto de 10% e prazo até 12/11.  [editar]  │
│  valor R$ 8.500  prazo 12/11  status Em negociação           │
│  fonte: msg #2 ("consigo fechar por 7.650 se…")              │
└────────────────────────────────────────────────────────────┘
```

### Tela: Thread (mensagens + resumo em streaming) — ADR-10

```
┌───────────────────────────────┬─────────────────────────────┐
│ Proposta site institucional   │ ● Analisando — Redator      │
│ ────────────────────────────  │ [■■■■■■░░░░]  [ Cancelar ]  │
│ De: contato@empresaX.com      │                             │
│ "Consegue fechar por 7.650    │ Cliente pediu desconto de   │
│  se entregar até 12/11?"      │ 10% (fonte: msg #2) e prazo │
│                   2 nov       │ até 12/11. Valor sugerido▌  │
│ ────────────────────────────  │   ← texto cresce aqui       │
│ De: voce                      │                             │
│ "Consigo sim, envio hoje…"    │ Valor: R$ 8.500 (banda)      │
│                   2 nov       │ Prazo: 12/11                │
│                               │ Status: Em negociação        │
│                               │ [ Exportar ] [ Reanalisar ] │
└───────────────────────────────┴─────────────────────────────┘
```

### Tela: Configurações

```
┌────────────────────────────────────────────────────────────┐
│  Configurações                                              │
│  Provedor de IA  [ OpenAI ▾ ]   Modelo [ gpt-… ▾ ]          │
│  Máx. turnos     [ 12 ]   Teto de tokens [ 40000 ]          │
│  Contas de e-mail: contato@… (ativa)      [ gerenciar ]     │
│  Verificar nova versão ao abrir  [ ✓ ]                      │
│  Banco: C:\Users\…\AppData\Roaming\Propostas  [ abrir pasta]│
└────────────────────────────────────────────────────────────┘
```

### Tela: Execuções (observabilidade — RF-14)

```
┌────────────────────────────────────────────────────────────┐
│  Execuções                                                  │
│  Data    Cliente   Agente final  Turnos  Tokens   Status    │
│  2/11    EmpresaX  redator       7       18.240   válido    │
│  2/11    EmpresaX  —             3       6.100    cancelado │
│  1/11    StudioY   analista      12      40.000   orç. exc. │
└────────────────────────────────────────────────────────────┘
```

---

## Fluxos de Usuário (User Flows)

### Fluxo: Primeira execução (onboarding)
1. Usuário abre o app sem dados → **estado vazio** (3 passos, "Analisar" desabilitado) (ADR-2).
2. Clica "Conectar" → **onboarding**, passo 1 (conta IMAP) → "Testar conexão" mostra OK inline.
3. Avança ao passo 2 (chave de IA) → salva no keyring → passo 3 (primeira sync) → importa threads.
4. Conclui → **pipeline** com clientes e threads vinculados.

### Fluxo: Analisar uma thread
1. Em **cliente**, seleciona uma thread → **thread** (mensagens à esquerda, resumo à direita).
2. Clica "Analisar" → aparece **BarraExecucaoAgente** com agente ativo (Triagem→Analista→Redator).
3. Texto do resumo cresce incrementalmente; campos valor/prazo/status preenchem com fonte citada (RF-06).
4. Conclui → resumo `VALIDO` persistido; botões "Exportar"/"Reanalisar" habilitados.
   - Se falhar no meio → resumo marcado `INCOMPLETO`; resumo anterior continua exibido (RN-08) + "tentar de novo".

### Fluxo: Cancelar análise longa
1. Durante a análise, usuário clica "Cancelar" na barra.
2. Execução encerra em ≤ 2 s; resumo anterior permanece; registro na tela de Execuções como `cancelado` (RF-10).

### Fluxo: Fechar uma proposta
1. Em **pipeline**, abre o cartão da proposta → altera status para "Ganha"/"Perdida".
2. Status persiste; lista reflete após reabrir (RF-07).

### Fluxo: Reanálise por mensagem nova
1. Clica "Sincronizar" → chega mensagem nova → thread marcada "(nova)".
2. Clica "Analisar" na thread → só mensagens novas entram no contexto (RF-13/RN-04).

---

## Componentes e Widgets

| Componente | Props/Estado | Comportamento |
|---|---|---|
| `Onboarding` | `passo:int`, `resultado_teste:str\|None` | Bloqueia "Avançar" até teste de conexão OK; salva segredo no keyring |
| `EstadoVazio` | `tem_conta:bool` | Habilita/desabilita CTAs conforme progresso do onboarding |
| `ListaPropostas` | `propostas:list`, `filtro:{busca,status}` | Reordenável; filtro reativo; cor por status |
| `CartaoProposta` | `proposta:Proposta` | Mostra valor/prazo/status; clique abre detalhe |
| `ListaThreads` | `threads:list`, `marca_nova:set[int]` | Selo "(nova)" quando há `Message-ID` não analisado |
| `PainelResumo` | `texto:str`, `status:StatusResumo`, `evidencias:list` | Cresce por chunks; mostra campos com fonte; desabilita ações em erro |
| `BarraExecucaoAgente` | `agente_ativo:str`, `progresso:float`, `cancelavel:bool` | Indica Triagem/Analista/Redator; expõe Cancelar |
| `SeletorContaEmail` | `contas:list`, `ativa_id:int` | Troca a conta da sincronização |
| `TelaExecucoes` | `execucoes:list[ExecucaoAgente]` | Tabela agente final/turnos/tokens/status |
| `AvisoNaoBloqueante` | `texto:str`, `nivel` | Usado em falha de IMAP offline sem travar navegação |

---

## Etapas de Implementação Visual

### Etapa 1 — Casca do app e pipeline (sem IA)
**O que o usuário vê:** a janela abre no **pipeline**, com **estado vazio** quando não há dados; criar cliente/proposta funciona.
**Critério de aceite:**
- Pipeline renderiza os 5 status e o filtro por status/nome funciona.
- Cartão reflete valor/prazo/status persistidos.
- "Analisar" aparece desabilitado sem conta conectada.
**Arquivos:** `ui/app.py`, `ui/estado.py`, `ui/views/pipeline.py`, `ui/componentes/cartao_proposta.py`.

### Etapa 2 — Onboarding e lista de clientes
**O que o usuário vê:** assistente de 3 passos conecta a conta e a tela de cliente lista threads importadas.
**Critério de aceite:**
- "Avançar" bloqueado até "Testar conexão" retornar OK.
- Lista de threads mostra contagem e selo "(nova)" quando aplicável.
- `AvisoNaoBloqueante` aparece em falha de sincronização sem travar a navegação.
**Arquivos:** `ui/views/onboarding.py`, `ui/views/clientes.py`, `ui/componentes/aviso.py`.

### Etapa 3 — Thread + resumo em streaming
**O que o usuário vê:** painel de resumo cresce em tempo real, com agente ativo e botão Cancelar.
**Critério de aceite:**
- Texto cresce incrementalmente; barra indica o agente atual (ADR-10).
- Campos extraídos exibem a fonte citada; campo sem evidência fica vazio.
- Cancelar responde em ≤ 2 s e mantém o resumo anterior.
**Arquivos:** `ui/views/thread.py`, `ui/componentes/resumo.py`, `ui/componentes/barra_execucao.py`.

### Etapa 4 — Configurações, execuções e exportação
**O que o usuário vê:** tela de Configurações persistindo provedor/modelo/limites; tela de Execuções com custo.
**Critério de aceite:**
- Trocar modelo e reabrir mantém a escolha (RF-12).
- Execuções listam agente final, turnos e tokens (RF-14).
- Exportar gera `.md`/`.csv` reabrível.
**Arquivos:** `ui/views/configuracoes.py`, `ui/views/execucoes.py`.

### Etapa 5 — Polimento de tema e estados de erro
**O que o usuário vê:** tema consistente, mensagens de erro legíveis (chave inválida vs. sem créditos) e estado offline claro.
**Critério de aceite:**
- Nenhuma tela exibe stack trace; erros usam linguagem do usuário.
- Estados `INCOMPLETO`/`ORCAMENTO_EXCEDIDO`/`SEM_CONTEUDO` têm representação visual distinta e não confundem com `VALIDO`.
**Arquivos:** ajustes em `ui/componentes/resumo.py`, `ui/views/*`, tema em `ui/app.py`.
