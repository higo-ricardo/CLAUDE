# Tabelas e figuras no `.docx` (opcional)

O `docx_builder.py` monta tabelas e figuras a partir de campos opcionais do
`config.json`. Sem essas chaves, o comportamento é idêntico ao anterior (só
texto, resumo/abstract, seções e referências). O script **não coleta dados, não
gera gráficos e não altera números**: ele apenas insere conteúdo já pronto com
legenda, fonte/notas e formatação mecânica.

## Regras editoriais (ABNT / NBR 6022)

- Numere tabelas e figuras sequencialmente no corpo (`Tabela 1`, `Figura 1`...).
  O `docx_builder.py` gera essa numeração automaticamente; use `"id"` apenas se
  o periódico exigir outra identificação.
- No texto, chame cada tabela/figura pelo número antes de apresentá-la
  (ex.: "A Tabela 1 mostra..."). O script não insere chamadas automaticamente.
- Tabela: título acima da tabela, fonte e notas abaixo (padrão do script). Use
  tabelas para dados estruturados; não use para exibir imagens.
- Figura: legenda acima da imagem, fonte e notas abaixo. Inclua crédito quando a
  imagem não for dos autores e verifique direitos de uso.
- Título da tabela/figura deve ser conciso e descritivo; fonte deve indicar
  origem ("Fonte: elaborada pelos autores." ou referência à fonte). O
  `docx_builder.py` prefixa `Fonte:` e `Nota:` quando você não inclui o prefixo.
- Revise a versão em PDF: quebras de página, legendas separadas da tabela/figura,
  imagens cortadas e tamanho de fonte em tabelas longas.

## Estrutura no `config.json`

### Tabela

```json
{
  "tabelas": [
    {
      "id": "Tabela 1",
      "titulo": "Perfil dos participantes",
      "secao": "Resultados",
      "cabecalhos": ["Variável", "n", "%"],
      "linhas": [
        ["Idade (anos, média)", "50", "100"],
        ["Sexo feminino", "25", "50"]
      ],
      "fonte": "Fonte: elaborada pelos autores.",
      "notas": "Nota: dados da pesquisa.",
      "larguras_cm": [6, 2, 2],
      "ordem": 1
    }
  ]
}
```

Campos:

| Campo | Obrigatório? | Descrição |
|---|---|---|
| `titulo` | recomendado | Título/legenda. Sem ele fica só a identificação (`Tabela 1`). |
| `cabecalhos` | sim | Lista não vazia com os rótulos das colunas. Alias: `colunas`, `headers`. |
| `linhas` | sim | Lista de listas (células). Linhas mais curtas são completadas com vazio; linhas mais longas que os cabeçalhos geram erro. Alias: `dados`, `rows`. |
| `secao` | não | Título da seção (sem diferenciar acentos/maiúsculas) após a qual a tabela entra. Sem `secao`, entra ao final do corpo, antes das referências. Alias: `apos_secao`. |
| `id` | não | Identificação customizada; padrão: `Tabela N`. Alias: `identificador`. |
| `fonte` | não | Texto completo da fonte; se não começar com `Fonte:`/`Source:`, o script prefixa `Fonte: `. Alias: `source`. |
| `notas` | não | Texto de observação; o script prefixa `Nota: ` se necessário. Alias: `nota`, `notes`. |
| `larguras_cm` | não | Uma largura (cm) por coluna; se omitido, o Word ajusta automaticamente. Alias: `col_widths_cm`. |
| `ordem` | não | Número para ordenar tabelas/figuras dentro da mesma seção (padrão: tabelas antes de figuras, na ordem do config). |

### Figura

```json
{
  "figuras": [
    {
      "titulo": "Fluxo metodológico",
      "secao": "Método",
      "caminho": "figuras/fluxo.png",
      "largura_cm": 14,
      "fonte": "Fonte: elaborada pelos autores.",
      "notas": "Nota: elaborada com base no protocolo do estudo.",
      "ordem": 1
    }
  ]
}
```

Campos:

| Campo | Obrigatório? | Descrição |
|---|---|---|
| `titulo` | recomendado | Legenda acima da imagem. Sem ele fica só a identificação (`Figura 1`). |
| `caminho` | sim | Arquivo de imagem local (PNG, JPEG ou GIF suportados pelo `python-docx`). Relativo ao diretório do `config.json` (ou absoluto). Alias: `arquivo`, `imagem`, `path`, `file`. URLs remotas não são baixadas; baixe a imagem antes. |
| `secao` | não | Título da seção após a qual a figura entra; sem `secao`, entra no fim do corpo, antes das referências. Alias: `apos_secao`. |
| `largura_cm` | não | Largura em cm (padrão `15`). Deve ser positiva e, para caber em uma página A4 com margens 3+2 cm, não convém passar de ~16 cm. Alias: `largura`. |
| `id` | não | Identificação customizada; padrão: `Figura N`. Alias: `identificador`. |
| `fonte`, `notas` | não | Como nas tabelas. |
| `ordem` | não | Ordena figuras/tabelas dentro da mesma seção. |

### Colocação dentro da própria seção

Em vez da lista global, também é possível declarar `tabelas` e/ou `figuras`
dentro de um objeto de `secoes`:

```json
{
  "secoes": [
    {
      "titulo": "Resultados",
      "texto": "Texto dos resultados.",
      "tabelas": [{"titulo": "Resumo", "cabecalhos": ["A", "B"], "linhas": [[1, 2]]}]
    }
  ]
}
```

Nesse caso a âncora é a própria seção; um campo `secao` explícito no item ainda
tem prioridade. A ordem de renderização segue `ordem` (quando definida) e depois
tipo/sequência; a numeração automática é sequencial no documento para cada tipo.

## Erros de configuração

O `docx_builder.py` interrompe com erro claro (em vez de omitir silenciosamente)
quando:

- a seção indicada em `secao`/`apos_secao` não existe no config;
- uma tabela não tem `cabecalhos` ou alguma linha excede o número de colunas;
- uma figura não tem `caminho`, aponta para arquivo inexistente/URL remota, ou
  tem largura inválida;
- `larguras_cm` não tem uma entrada por coluna.

Isso evita gerar um `.docx` aparentemente válido com conteúdo faltando.
