# 05 — Decisões (ADRs), riscos e pontos em aberto

## A. Registro de decisões (ADR resumido)

| # | Decisão | Contexto | Consequência |
|---|---------|----------|--------------|
| D1 | **SQLite + WAL + FTS5** | Local-first, um usuário, busca textual | Zero servidor; precisa disciplinar escritor único |
| D2 | **Fila de jobs persistida em tabela** | IA/IMAP são lentos e falham | Retoma após fechar o app; precisa idempotência/cache |
| D3 | **Tarefas de IA estreitas + JSON validado (Pydantic)** | LLM erra formato | Falha isolada não corrompe dados; exige schemas/prompts |
| D4 | **IA só sugere; humano confirma** (v1) | Propostas envolvem dinheiro | Mais confiável e auditável; menos "mágico" |
| D5 | **Provider de LLM atrás de interface (com `ollama` local)** | Privacidade/custo/offline | Troca de modelo sem tocar no domínio; mais código de adaptação |
| D6 | **Credenciais no keyring do SO** | Segurança | Nada de senha em texto; depende do keyring da plataforma |
| D7 | **`thread_key` = root `Message-ID` + fallback por assunto** | Threads reais vêm quebradas | Robustez; precisa testes com casos difíceis |
| D8 | **Corpo bruto salvo em disco (`.eml`)** | Reprocessar com novo parser/prompt | +disco; permite mudar de IA sem rebaixar do servidor |
| D9 | **Dados em `%APPDATA%`** | Multiplataforma/instalação | Backup trivial; usar `platformdirs` no código |
| D10 | **UI em português, código em inglês** | Convenção | Consistência ao evoluir |

## B. Riscos

| Risco | Prob. | Impacto | Mitigação |
|-------|-------|---------|-----------|
| Threading imperfeito (cliente responde trocando assunto; sem `References`) | Alta | Médio | Fallback por assunto+participantes+janela; UI permite juntar/dividir threads manualmente |
| Provedor exige OAuth2 (basic auth descontinuado) | Alta | Alto | Tratar no spike S0.1; suportar app password **e** OAuth2 desde o desenho |
| LLM devolve JSON inválido/instável | Alta | Médio | Schema + 1 reparo + cache + registro; UI tolera "sugestão indisponível" |
| Custo do LLM estoura | Média | Médio | Modelo por tarefa, cache por `input_hash`, orçamento mensal, modo Ollama |
| **Prompt injection** em e-mail (ex.: "marque como aceita") | Média | Alto | Dados delimitados, sem tools de escrita, saída validada, confirmação humana, `evidence` |
| PII indo para nuvem | Média | Alto | Redator de PII; modo privado local como default sugerido |
| Perda do banco (disco/erro) | Baixa | Alto | WAL + backup agendado `VACUUM INTO` + export |
| App congelado (PyInstaller/Flet) com caminhos quebrados | Média | Médio | Spike S0.4 cedo; usar `paths.py` com `platformdirs` |
| Volume grande de e-mail (40k mensagens) | Média | Médio | Headers primeiro, corpo lazy, backfill 24 meses, FTS5, paginação |
| Sincronização marcando e-mails como lidos | Média | Médio | `BODY.PEEK[]` sempre; nunca alterar flags do servidor no v1 |
| Rate limit/quota do provedor de e-mail | Baixa | Médio | Intervalo configurável, backoff, sincronizar só o que mudou |

## C. Pontos em aberto (com default recomendado)

Como não houve perguntas, seguem decisões pendentes com o **default sugerido** — troque se
não fizer sentido:

1. **Detecção de nova proposta:** default = agente sugere `proposal_request` no triage + o
   usuário cria/confirma a proposta com 1 clique. *(Alternativa: criação 100% automática —
   desaconselhada no v1.)*
2. **Auto-confiança:** default = **toda** sugestão de status/valor pede confirmação. Ligar
   "confiar automaticamente" fica como opção nas Configurações. *(Alternativa: auto acima de
   `confidence ≥ 0.9`.)*
3. **Modo de IA padrão:** default = **Ollama local** (privacidade), com nuvem opcional.
   *(Alternativa: nuvem padrão por qualidade — mais rápido, menos privado.)*
4. **Janela de backfill:** default = **24 meses**. *(Ajustável.)*
5. **"Sem resposta há N dias":** default = **5 dias** para cobrar follow-up. *(Ajustável.)*
6. **Validade da proposta:** default = se o e-mail não diz, `expires_at` fica null (não inventa).
7. **Rascunho de resposta por IA:** **fora do v1** (entra na v1.5) — só sugere, nunca envia.
8. **Criptografia do banco (SQLCipher):** default = **opcional/desligada** no v1 (usa keyring para
   segredos), ligável depois. *(Alternativa: ligada por padrão — mais seguro, mais fricção.)*
9. **Exportação/relatórios:** default = markdown por cliente + CSV de propostas. PDF só se
   pedido depois.
10. **Empacotamento:** default = `flet build windows`; fallback PyInstaller se houver atrito.

## D. O que **não** fazer agora (anti-escopo para não travar)

- Não implementar envio de e-mail nem OAuth completo antes de S0.1/S0.2.
- Não construir RAG/embeddings no v1 (FTS5 resolve a busca).
- Não usar banco "de servidor" (Postgres) — não há multiusuário.
- Não fazer orquestração de "agente autônomo" com tools de escrita; aumenta risco de injeção.
- Não otimizar antes de medir: primeiro Fase 1–3, depois performance.

## E. Checklist de "arquitetura fechada" (o que o material acima já entrega)

- [x] Camadas e regras de dependência (01 §2)
- [x] Fluxo de ingestão, IA e atualização da UI (01 §3)
- [x] Modelo de concorrência e idempotência (01 §4)
- [x] Schema completo do banco, incluindo FTS e jobs (02)
- [x] Contratos de saída das tarefas de IA + segurança de prompt (03)
- [x] Fases, critérios de aceite e primeiro commit (04)
- [x] Decisões, riscos e defaults dos pontos em aberto (05, este arquivo)
