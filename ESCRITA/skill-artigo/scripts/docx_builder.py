#!/usr/bin/env python3
"""
docx_builder.py — monta o .docx final do artigo científico. Aplica formatação
mecânica fixa (fonte, margens, espaçamento, blocos de resumo/abstract, numeração
opcional de seção, tabelas e figuras) — nunca gera conteúdo, só monta o que já
foi redigido.

Uso:
  python docx_builder.py --config artigo.json --out artigo.docx

Formato de --config (ver assets/config_exemplo.json):
{
  "meta": {
    "titulo": "...",
    "autores": ["Nome Completo (afiliação/instituição)"],
    "resumo": "...", "palavras_chave": ["...", "...", "..."],
    "abstract": "...", "keywords": ["...", "...", "..."],
    "periodico_alvo": "...", "norma_citacao": "abnt|apa|vancouver",
    "nota_origem": ""   // opcional — ver aviso de autoplágio no SKILL.md
  },
  "secoes": [
    {"titulo": "Introdução", "texto": "Parágrafo 1.\n\nParágrafo 2."},
    {"titulo": "Método", "texto": "..."}
  ],
  "tabelas": [
    {
      "titulo": "Perfil dos participantes",       // recomendado para legenda
      "id": "Tabela 1",                            // opcional; padrão: numeração automática
      "secao": "Resultados",                       // opcional; se ausente, vai ao fim do corpo
      "cabecalhos": ["Variável", "n", "%"],        // alias: colunas / headers
      "linhas": [["Idade", "50", "100"]],          // alias: dados / rows
      "fonte": "Fonte: elaborada pelos autores.",  // opcional
      "notas": "Nota: ...",                        // opcional
      "ordem": 1,                                  // opcional; ordena itens da mesma seção
      "larguras_cm": [5, 3, 3]                     // opcional
    }
  ],
  "figuras": [
    {
      "titulo": "Fluxo metodológico",              // recomendado para legenda
      "id": "Figura 1",                            // opcional; padrão: numeração automática
      "secao": "Método",                           // opcional; se ausente, vai ao fim do corpo
      "caminho": "figuras/fluxo.png",              // relativo ao config (ou absoluto)
      "largura_cm": 14,                            // opcional; padrão 15 cm
      "fonte": "Fonte: elaborada pelos autores.",  // opcional
      "notas": "Nota: ...",                        // opcional
      "ordem": 1                                   // opcional
    }
  ],
  "numerar_secoes": false,          // opcional, default false (comum em artigos)
  "referencias": ["..."],           // opcional (lista pronta)
  "referencias_log": "research_log.json"   // opcional (gera via reference_formatter)
}

Tabelas e figuras podem ficar na lista global (com "secao" indicando depois de
qual seção entram) ou dentro de uma seção, nos campos "tabelas"/"figuras"
(nesse caso "secao" é implícita, mas pode ser sobrescrita). Sem "secao", entram
ao final do corpo, antes das referências. Os caminhos de imagem são relativos ao
diretório do arquivo de config (ou ao diretório atual, na API sem base_dir).
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

sys.path.insert(0, str(Path(__file__).parent))
from reference_formatter import gerar_lista_referencias  # noqa: E402
from research_log import carregar as carregar_log  # noqa: E402

FONTE = "Times New Roman"
TAM_TEXTO = Pt(12)
PRETO = RGBColor(0, 0, 0)


def _normalizar_chave(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


def _set_margens_e_fonte(doc: Document) -> None:
    for section in doc.sections:
        section.top_margin = Cm(3)
        section.left_margin = Cm(3)
        section.bottom_margin = Cm(2)
        section.right_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name = FONTE
    normal.font.size = TAM_TEXTO
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(0)


def _add_page_number_footer(doc: Document) -> None:
    section = doc.sections[0]
    footer = section.footer
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run()
    fld1 = OxmlElement("w:fldChar"); fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = "PAGE"
    fld2 = OxmlElement("w:fldChar"); fld2.set(qn("w:fldCharType"), "end")
    run._r.append(fld1); run._r.append(instr); run._r.append(fld2)


def _paragrafo(doc, texto, alinhamento=WD_ALIGN_PARAGRAPH.JUSTIFY, recuo=True,
               tamanho=TAM_TEXTO, negrito=False, italico=False, espacamento=1.5):
    p = doc.add_paragraph()
    p.alignment = alinhamento
    if recuo:
        p.paragraph_format.first_line_indent = Cm(1.25)
    p.paragraph_format.line_spacing = espacamento
    run = p.add_run(texto)
    run.font.name = FONTE
    run.font.size = tamanho
    run.font.color.rgb = PRETO
    run.bold = negrito
    run.italic = italico
    return p


def _add_cabecalho(doc: Document, meta: dict) -> None:
    _paragrafo(doc, meta.get("titulo") or "",
               alinhamento=WD_ALIGN_PARAGRAPH.CENTER, recuo=False, tamanho=Pt(14), negrito=True)
    doc.add_paragraph()

    autores = meta.get("autores", [])
    if autores:
        _paragrafo(doc, "; ".join(autores), alinhamento=WD_ALIGN_PARAGRAPH.CENTER,
                   recuo=False, tamanho=Pt(11))
    doc.add_paragraph()

    if meta.get("nota_origem"):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        run = p.add_run(meta["nota_origem"])
        run.font.name = FONTE
        run.font.size = Pt(9)
        run.italic = True
        doc.add_paragraph()


def _add_resumo_abstract(doc: Document, meta: dict) -> None:
    def bloco(rotulo, texto, termos, rotulo_termos):
        p_tit = doc.add_paragraph()
        run = p_tit.add_run(rotulo)
        run.font.name = FONTE; run.font.size = TAM_TEXTO; run.bold = True; run.font.color.rgb = PRETO
        _paragrafo(doc, texto, recuo=False, espacamento=1.0)
        if termos:
            p = doc.add_paragraph()
            run_lbl = p.add_run(f"{rotulo_termos}: ")
            run_lbl.font.name = FONTE; run_lbl.font.size = TAM_TEXTO; run_lbl.bold = True
            run_lbl.font.color.rgb = PRETO
            run_txt = p.add_run("; ".join(termos) + ".")
            run_txt.font.name = FONTE; run_txt.font.size = TAM_TEXTO; run_txt.font.color.rgb = PRETO
        doc.add_paragraph()

    bloco("RESUMO", meta.get("resumo") or "",
          meta.get("palavras_chave", []) or [], "Palavras-chave")
    bloco("ABSTRACT", meta.get("abstract") or "",
          meta.get("keywords", []) or [], "Keywords")


def _add_secao(doc: Document, secao: dict, contador: int, numerar: bool) -> None:
    titulo = secao["titulo"].strip()
    texto = secao.get("texto", "")
    prefixo = f"{contador} " if numerar else ""

    heading = doc.add_paragraph(style="Heading 1")
    heading.paragraph_format.line_spacing = 1.5
    run = heading.add_run(f"{prefixo}{titulo.upper()}")
    run.font.name = FONTE
    run.font.size = TAM_TEXTO
    run.font.color.rgb = PRETO
    run.bold = True

    for paragrafo in [p for p in texto.split("\n\n") if p.strip()]:
        _paragrafo(doc, paragrafo.strip())


def _add_referencias(doc: Document, referencias: list) -> None:
    titulo = doc.add_paragraph()
    titulo.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = titulo.add_run("REFERÊNCIAS")
    run.font.name = FONTE; run.font.size = TAM_TEXTO; run.bold = True; run.font.color.rgb = PRETO
    doc.add_paragraph()
    for ref in referencias:
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(12)
        run = p.add_run(ref)
        run.font.name = FONTE; run.font.size = TAM_TEXTO; run.font.color.rgb = PRETO


# --------------------------------------------------- tabelas e figuras ----

def _campo_item(dados: dict, *nomes, padrao=None):
    for nome in nomes:
        if nome in dados and dados[nome] is not None:
            return dados[nome]
    return padrao


def _lista_de_itens(container: dict, chave: str):
    valor = container.get(chave)
    if valor is None:
        return []
    if not isinstance(valor, (list, tuple)):
        raise ValueError(f"'{chave}' deve ser uma lista.")
    return list(valor)


def _ordem_item(dados: dict) -> float:
    ordem = dados.get("ordem")
    if ordem is None or ordem == "":
        return float("inf")
    try:
        return float(ordem)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'ordem' inválida em tabela/figura: {ordem!r}") from exc


def _preparar_itens(config: dict):
    """Coleta tabelas/figuras e associa cada uma à seção de destino."""
    secoes = config.get("secoes", []) or []
    indices_por_titulo = {}
    for indice, secao in enumerate(secoes):
        chave = _normalizar_chave(secao.get("titulo", ""))
        if chave and chave not in indices_por_titulo:
            indices_por_titulo[chave] = indice

    itens = []
    sequencia = 0

    def adicionar(tipo, dados, secao_padrao=None):
        nonlocal sequencia
        if not isinstance(dados, dict):
            raise ValueError(f"Cada {tipo} deve ser um objeto JSON.")
        secao = _campo_item(dados, "secao", "apos_secao", padrao=secao_padrao)
        secao_idx = None
        if secao:
            chave = _normalizar_chave(secao)
            if chave not in indices_por_titulo:
                raise ValueError(
                    f"{tipo.capitalize()} aponta para seção inexistente: {secao!r}. "
                    f"Seções disponíveis: {[s.get('titulo') for s in secoes]}"
                )
            secao_idx = indices_por_titulo[chave]
        itens.append({"tipo": tipo, "dados": dados, "secao_idx": secao_idx, "seq": sequencia})
        sequencia += 1

    for tabela in _lista_de_itens(config, "tabelas"):
        adicionar("tabela", tabela)
    for figura in _lista_de_itens(config, "figuras"):
        adicionar("figura", figura)

    for secao in secoes:
        titulo_secao = secao.get("titulo", "")
        for tabela in _lista_de_itens(secao, "tabelas"):
            adicionar("tabela", tabela, titulo_secao)
        for figura in _lista_de_itens(secao, "figuras"):
            adicionar("figura", figura, titulo_secao)

    por_secao = {}
    for item in itens:
        por_secao.setdefault(item["secao_idx"], []).append(item)
    for lista in por_secao.values():
        lista.sort(key=lambda it: (
            _ordem_item(it["dados"]),
            0 if it["tipo"] == "tabela" else 1,
            it["seq"],
        ))
    return por_secao


def _rotulo_item(dados: dict, tipo: str, numero: int) -> str:
    ident = str(_campo_item(dados, "id", "identificador", padrao="") or "").strip()
    if not ident:
        ident = f"{'Tabela' if tipo == 'tabela' else 'Figura'} {numero}"
    titulo = str(_campo_item(dados, "titulo", "caption", padrao="") or "").strip()
    return f"{ident} – {titulo}" if titulo else ident


def _paragrafo_auxiliar(doc: Document, texto: str, tamanho=Pt(10), manter_com_proximo=False):
    p = _paragrafo(doc, texto, alinhamento=WD_ALIGN_PARAGRAPH.LEFT, recuo=False,
                   tamanho=tamanho, espacamento=1.0)
    if manter_com_proximo:
        p.paragraph_format.keep_with_next = True
    return p


def _add_fonte_notas(doc: Document, dados: dict) -> None:
    fonte = _campo_item(dados, "fonte", "source", padrao="")
    if fonte:
        fonte = str(fonte).strip()
        if not re.match(r"^(fonte|source)\b", fonte, re.I):
            fonte = f"Fonte: {fonte}"
        _paragrafo_auxiliar(doc, fonte, tamanho=Pt(9))

    notas = _campo_item(dados, "notas", "nota", "notes", padrao="")
    if notas:
        if isinstance(notas, (list, tuple)):
            notas = " ".join(str(n).strip() for n in notas if str(n).strip())
        notas = str(notas).strip()
        if notas and not re.match(r"^notas?\b", notas, re.I):
            notas = f"Nota: {notas}"
        if notas:
            _paragrafo_auxiliar(doc, notas, tamanho=Pt(9))


def _preencher_celula(celula, texto, negrito=False, alinhamento=WD_ALIGN_PARAGRAPH.LEFT,
                      tamanho=Pt(10)) -> None:
    p = celula.paragraphs[0]
    for run_existente in list(p.runs):
        run_existente._r.getparent().remove(run_existente._r)
    p.alignment = alinhamento
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run("" if texto is None else str(texto))
    run.font.name = FONTE
    run.font.size = tamanho
    run.font.color.rgb = PRETO
    run.bold = negrito


def _add_tabela(doc: Document, dados: dict, numero: int) -> None:
    cabecalhos = _campo_item(dados, "cabecalhos", "colunas", "headers", padrao=None)
    linhas = _campo_item(dados, "linhas", "dados", "rows", padrao=[])
    if not isinstance(cabecalhos, (list, tuple)) or not cabecalhos:
        raise ValueError("Tabela sem 'cabecalhos' (lista não vazia).")
    if not isinstance(linhas, (list, tuple)):
        raise ValueError("Tabela com 'linhas' inválida: esperada uma lista de linhas.")
    cabecalhos = [str(c) if c is not None else "" for c in cabecalhos]
    ncols = len(cabecalhos)

    linhas_normalizadas = []
    for i, linha in enumerate(linhas):
        if not isinstance(linha, (list, tuple)):
            raise ValueError(f"Linha {i + 1} da tabela não é uma lista: {linha!r}")
        if len(linha) > ncols:
            raise ValueError(
                f"Linha {i + 1} da tabela tem {len(linha)} células, "
                f"mais que as {ncols} colunas dos cabeçalhos."
            )
        valores = [str(v) if v is not None else "" for v in linha]
        valores += [""] * (ncols - len(valores))
        linhas_normalizadas.append(valores)

    _paragrafo_auxiliar(doc, _rotulo_item(dados, "tabela", numero), tamanho=Pt(10),
                        manter_com_proximo=True)

    tabela = doc.add_table(rows=1, cols=ncols)
    tabela.style = "Table Grid"
    tabela.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabela.autofit = True

    for i, texto in enumerate(cabecalhos):
        _preencher_celula(tabela.rows[0].cells[i], texto, negrito=True,
                          alinhamento=WD_ALIGN_PARAGRAPH.CENTER)

    for valores in linhas_normalizadas:
        celulas = tabela.add_row().cells
        for i, valor in enumerate(valores):
            _preencher_celula(celulas[i], valor)

    larguras = _campo_item(dados, "larguras_cm", "col_widths_cm", padrao=None)
    if larguras:
        if not isinstance(larguras, (list, tuple)) or len(larguras) != ncols:
            raise ValueError("'larguras_cm' deve ter uma entrada por coluna da tabela.")
        for linha in tabela.rows:
            for i, largura in enumerate(larguras):
                try:
                    linha.cells[i].width = Cm(float(largura))
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Largura de coluna inválida: {largura!r}") from exc

    _add_fonte_notas(doc, dados)


def _resolver_caminho_imagem(dados: dict, base_dir: Path) -> Path:
    caminho = _campo_item(dados, "caminho", "arquivo", "imagem", "path", "file", padrao="")
    if not caminho:
        raise ValueError("Figura sem 'caminho' de imagem.")
    caminho = str(caminho).strip()
    if re.match(r"^https?://", caminho, re.I):
        raise ValueError("Figura deve usar arquivo de imagem local, não URL remota.")
    path = Path(caminho)
    if not path.is_absolute():
        path = base_dir / path
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Imagem da figura não encontrada: {path}")
    return path


def _add_figura(doc: Document, dados: dict, numero: int, base_dir: Path) -> None:
    caminho = _resolver_caminho_imagem(dados, base_dir)
    largura = _campo_item(dados, "largura_cm", "largura", padrao=15)
    try:
        largura_cm = float(largura)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Largura inválida para a figura: {largura!r}") from exc
    if largura_cm <= 0:
        raise ValueError(f"Largura da figura deve ser positiva: {largura_cm}")

    rotulo = _rotulo_item(dados, "figura", numero)
    _paragrafo_auxiliar(doc, rotulo, tamanho=Pt(10), manter_com_proximo=True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run()
    inline = run.add_picture(str(caminho), width=Cm(largura_cm))
    doc_pr = getattr(inline._inline, "docPr", None)
    if doc_pr is not None:
        doc_pr.set("descr", str(_campo_item(dados, "titulo", "caption", padrao=rotulo)))

    _add_fonte_notas(doc, dados)


def _render_itens(doc: Document, itens: list, base_dir: Path, contadores: dict) -> None:
    for item in itens:
        tipo = item["tipo"]
        contadores[tipo] += 1
        if tipo == "tabela":
            _add_tabela(doc, item["dados"], contadores[tipo])
        else:
            _add_figura(doc, item["dados"], contadores[tipo], base_dir)


def montar_documento(config: dict, base_dir=None) -> Document:
    doc = Document()
    _set_margens_e_fonte(doc)
    _add_page_number_footer(doc)

    base_dir = Path(base_dir) if base_dir is not None else Path.cwd()
    por_secao = _preparar_itens(config)
    contadores = {"tabela": 0, "figura": 0}

    meta = config.get("meta", {})
    _add_cabecalho(doc, meta)
    _add_resumo_abstract(doc, meta)

    secoes = config.get("secoes", []) or []
    for indice, secao in enumerate(secoes):
        _add_secao(doc, secao, indice + 1, config.get("numerar_secoes", False))
        _render_itens(doc, por_secao.get(indice, []), base_dir, contadores)
    _render_itens(doc, por_secao.get(None, []), base_dir, contadores)

    referencias = config.get("referencias")
    estilo = meta.get("norma_citacao", "abnt")
    if not referencias and config.get("referencias_log"):
        log_path = Path(config["referencias_log"])
        if not log_path.is_absolute():
            log_path = base_dir / log_path
        log = carregar_log(log_path)
        referencias = gerar_lista_referencias(log, estilo)
    if referencias:
        doc.add_paragraph()
        _add_referencias(doc, referencias)

    return doc


def _cli():
    ap = argparse.ArgumentParser(description="Monta o .docx final do artigo científico")
    ap.add_argument("--config", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    doc = montar_documento(config, base_dir=args.config.parent)
    doc.save(str(args.out))
    print(f"Documento gerado em {args.out}")


if __name__ == "__main__":
    _cli()
