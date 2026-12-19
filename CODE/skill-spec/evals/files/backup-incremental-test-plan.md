# Plano de Testes — Backup Incremental

## Casos de Teste

| ID | Origem | Tipo | Cenário | Resultado esperado |
|---|---|---|---|---|
| **T-01** | RF-01 | unit | Origem sem mudanças desde o último backup | 0 arquivos copiados |
| **T-07** | RN-01 | unit | Plano com 5001 arquivos | Aborta antes de copiar e reporta o excesso |
| **T-08** | Caso de Borda | integration | Arquivo alterado durante a cópia | Erro registrado; os demais arquivos continuam |

## Ordem de Implementação

### Etapa 1 — Núcleo
**Casos:** T-01, T-07
**Depende de:** Etapa 1 do code-model

### Etapa 2 — Integração
**Casos:** T-08
**Depende de:** Etapa 2 do code-model
