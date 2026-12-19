# Transcript

## Pedido

"Crie uma spec de uma ferramenta CLI em Python que faz backup incremental de
pastas para um HD externo. Nada de IA — apenas a spec, para implementar depois."

## Abordagem

1. **Entendi o escopo**: o usuário não quer código de implementação, quer uma
   especificação técnica que sirva de base para implementar depois. Sem IA
   significa sem dependências de ML/LLM e, por extensão, sem serviços externos.

2. **Assumi restrições razoáveis** (não havia espaço para perguntar):
   - Alvo primário Windows (HD externo como `E:\`), mas portável.
   - Apenas biblioteca padrão do Python 3.10+.
   - Backup incremental do tipo "espelho do último estado" (não versionado).
   - Cada job grava em `<dest>/<job>/`, com manifest por job.

3. **Estruturei a spec** cobrindo:
   - Objetivo e não-objetivos (deixando claro o que fica de fora).
   - Requisitos funcionais numerados (comandos, incrementalidade, checksum,
     modo espelho, filtros, dry-run, manifest).
   - Requisitos não funcionais (dependências, portabilidade, segurança de
     dados, desempenho, logging, códigos de saída).
   - Modelo de dados (config de jobs e manifest em JSON).
   - CLI detalhada com opções e exemplo de saída.
   - Fluxo de execução, estrutura de código sugerida com assinaturas,
     estratégia de testes, riscos e critérios de aceitação.

4. **Decisões de projeto destacadas**: escrita atômica do manifest, nunca
   apagar fora de `<dest>/<job>/`, `--checksum` opcional para robustez contra
   `mtime` não confiável, `--dry-run` como cidadão de primeira classe.

## Arquivos produzidos

- `SPEC.md` — a especificação completa da ferramenta `hdbkup`.
- `transcript.md` — este resumo.

## Suposições declaradas

- Ferramenta chamada `hdbkup` (nome arbitrário, não especificado).
- Preferência por simplicidade e stdlib pura em vez de recursos avançados.
- Versionamento/histórico, compressão e criptografia foram colocados como
  não-objetivos, mencionados como possível trabalho futuro.
