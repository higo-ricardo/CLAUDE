# Formatação A4 e estrutura

Leia antes de redigir o sumário e antes de exportar o .docx.

## Título da proposta
No máximo 8 palavras (palavra composta com hífen conta como uma). Conte antes de
apresentar ao autor; se passar, proponha alternativas curtas.

## Capítulos
Curtos e progressivos: cada capítulo resolve uma etapa do problema do leitor.
No sumário, registre para cada um: etapa resolvida e o que ela libera para o
capítulo seguinte. Capítulo com duas etapas deve ser dividido; capítulo sem
etapa deve ser fundido ou cortado. Referência de tamanho (ajustável): 800 a 2.000 palavras.

## Formatação
| Elemento | Fonte Arial | Entrelinha |
|---|---|---|
| Texto | 12 | 1,5 |
| Citação direta com mais de 3 linhas | 10 | simples |
| Notas de rodapé | 10 | simples |
| Fontes e legendas de ilustrações/tabelas | 10 | simples |
| Títulos de ilustrações/tabelas | 12 | simples |
| Referências | 12 | simples |

Referências: alinhadas à margem esquerda, separadas por uma linha em branco.
Em notas de rodapé, também alinhadas à esquerda (tamanho 10).

Padrões adotados (não vieram do pedido; seguem o uso ABNT): margens 3 cm
(superior e esquerda) e 2 cm (inferior e direita); recuo de 4 cm na citação longa.

## Como escrever o Markdown
- Citação com mais de 3 linhas: bloco `>`. Citação curta: no próprio parágrafo, entre aspas.
- Boxes `> 💡` e `> ⚠️` não são tratados como citação.
- Ilustrações e tabelas: título em parágrafo próprio, acima ("Tabela 1 – ..."); "Fonte: ..." abaixo; imagem sem texto alternativo como legenda.
- Referências: sob um título "Referências"; valem até o próximo título do mesmo nível ou superior.

## Exportação
    python scripts/exporter.py --input ebook.md --format docx
    python scripts/exporter.py --input ebook.md --format pdf   # requer LibreOffice

Corrija os avisos antes de entregar. O script estima as 3 linhas pelo número de
caracteres; confira no arquivo final. EPUB tem layout fluido: o limite de título e
a estrutura de capítulos valem, mas A4, fonte e entrelinha não.
Trechos de código continuam monoespaçados.
