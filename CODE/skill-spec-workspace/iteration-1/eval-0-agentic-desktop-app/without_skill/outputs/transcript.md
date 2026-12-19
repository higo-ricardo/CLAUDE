# Transcript — como esta entrega foi produzida

## Objetivo
Como subagente sem usuário interativo, recebi o pedido: *fechar a arquitetura e o plano* de um
app desktop em **Python (Flet)** para freelancers acompanharem **propostas**, usando **agentes
de IA** para ler e-mails e resumir threads por cliente, com **banco local**. Não havia arquivos
de entrada e não pude fazer perguntas.

## Abordagem
1. **Delimitei o problema e as premissas** (registradas em `00-leia-me.md`) para poder avançar
   sem esclarecimentos: um usuário, Windows primeiro, IMAP (INBOX + Enviados), local-first,
   LLM em nuvem opcional e Ollama para modo privado, UI em pt-BR.
2. **Separei em artefatos independentes e na ordem em que o usuário os consome**: leia-me →
   arquitetura → modelo de dados → agentes → plano → decisões/riscos.
3. **Tomei as decisões de arquitetura que normalmente "travam" um projeto** e as registrei como
   ADRs (D1–D10), destacando os trade-offs: SQLite+WAL+FTS5, fila de jobs persistida, tarefas
   de IA estreitas com saída JSON validada, humano-no-loop, provider de LLM abstraído.
4. **Fechei os contratos que permitem começar a codar amanhã**: DDL completo do banco (02) e
   JSON schemas das três tarefas de IA com prompts-esqueleto (03).
5. **Trouxe o risco para o começo**: a Fase 0 do plano (04) contém quatro *spikes* (IMAP/OAuth,
   Flet com background, saída estruturada do LLM, empacotamento) justamente porque são os
   pontos que podem inviabilizar o resto.
6. **Registrei riscos e pontos em aberto com defaults recomendados** (05), para que o usuário
   ajuste o que discordar sem bloquear o início do desenvolvimento.

## Suposições-chave (para auditoria)
- Acesso por IMAP (senha de app ou OAuth2) às contas, incluindo a pasta *Enviados* — sem o
  outbound não há como medir "sem resposta há N dias".
- Local-first: o banco nunca é enviado; apenas texto (possivelmente redigido) vai ao LLM.
- A IA **sugere**; nenhuma ação externa (enviar e-mail, mudar status) acontece sem confirmação
  humana no v1.
- Codinome/nome de trabalho: **PropRadar** (pacote Python `propradar`).

## O que ficou de fora de propósito (anti-escopo)
Enviar e-mail pelo app, OAuth completo, embeddings/RAG, multiusuário, PDF/relatórios, mobile —
todos listados como evolução em 04 (Fase 5) e 05 (§D) para não travar o v1.

## Arquivos gerados (nesta pasta)
`00-leia-me.md`, `01-arquitetura.md`, `02-modelo-de-dados.md`, `03-agentes-de-ia.md`,
`04-plano-de-implementacao.md`, `05-decisoes-e-riscos.md`, `transcript.md`.

## Próximo passo recomendado ao usuário
Rodar a **Fase 0** (spikes) antes de estruturar o projeto; depois seguir a ordem do "primeiro
commit" em `04-plano-de-implementacao.md`. Se alguma premissa de `00-leia-me.md` §2 estiver
errada, os ajustes principais recaem sobre `01` (OAuth/segredos) e `05` (defaults).
