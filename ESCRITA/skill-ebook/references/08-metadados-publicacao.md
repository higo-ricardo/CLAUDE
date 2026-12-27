# 08 — Metadados e Publicação

**Agente**: COPYWRITER | **Estágio**: M8

---

## Objetivo
Preparar elementos editoriais e de marketing para publicação.
Metadados estruturados e checklist são gerados por `publisher.py`.
O COPYWRITER foca em copy criativo (blurb, página de vendas, bio).

---

## Antes de escrever copy: gerar dados

```bash
# Gera YAML completo para plataformas (KDP, Hotmart etc.)
python scripts/publisher.py --action metadata --project data/project.json

# Checklist pré-publicação com status atual
python scripts/publisher.py --action checklist --project data/project.json
```

Preencher `data/project.json` com os campos do briefing (M1) antes de executar.

---

## O que o COPYWRITER escreve (criativo)

### Blurb — Fórmula padrão
```
[Dor do leitor — 1-2 frases]
[Promessa do livro — 1-2 frases]
[Credencial do autor — 1 frase, se houver]
[CTA — 1 frase]
```
Gerar **2 versões**: curta (100 palavras) e longa (250 palavras).

### Página de Vendas

Campos: headline (benefício/transformação) + subheadline → "Para quem
é este ebook" (3-5 bullets) → "O que você vai aprender" (6-8 bullets)
→ CTA com preço → garantia (padrão BR: 7 dias).

### Bio do Autor
- **Curta** (50 palavras): para metadados da plataforma
- **Média** (150 palavras): para página de vendas
- **Longa** (300 palavras): para "Sobre o Autor" dentro do ebook

### Prompt de Capa para IA
```
[estilo visual], [paleta de cores], [elementos centrais],
[tipografia sugerida], [mood/atmosfera],
aspect ratio 6:9 (Kindle/ebook padrão)
```

---

## Campos obrigatórios em `project.json`

Para o `publisher.py` gerar metadados completos, garantir preenchidos:
`title`, `subtitle`, `author`, `genre`, `subgenre`, `keywords` (lista),
`language`/`language_code`, `estimated_pages`, `target_audience`,
`language_level`, `rating`, `publish_channel`, `output_format`, e — se
KDP — `kdp_category_1`/`kdp_category_2`. Ver `data/project.schema.json`
para o schema completo.
