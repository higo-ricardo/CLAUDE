#!/usr/bin/env python3
"""Aplica a formatação de references/14-formatacao-a4.md a um .docx."""
import argparse, re, sys
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph

QUOTE = {"quote", "intense quote", "block text", "citação longa", "citação"}
TITULO_IL = re.compile(r"^(figura|tabela|quadro|gr[áa]fico|ilustra[çc][ãa]o)\s+\d+\s*([-–—:]|$)", re.I)
FONTE = re.compile(r"^(fonte|legenda)\s*:", re.I)

def fmt(p, size, spacing):
    pf = p.paragraph_format
    pf.line_spacing = spacing
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    for r in p._p.iter(qn("w:r")):  # inclui runs dentro de hyperlinks
        rpr = r.get_or_add_rPr()
        if rpr.style == "VerbatimChar":  # código continua monoespaçado
            continue
        f = rpr.get_or_add_rFonts()
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            f.set(qn(a), "Arial")
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            f.attrib.pop(qn(a), None)
        rpr.sz_val = Pt(size)

def erro_titulo(titulo):
    n = len([w for w in titulo.split() if any(c.isalnum() for c in w)])
    return f"título com {n} palavras (máximo 8)." if n > 8 else None

def todos(doc):
    """Parágrafos do corpo, em ordem, incluindo os de tabelas."""
    for el in doc.element.body.iter(qn("w:p")):
        yield Paragraph(el, doc._body)

def notas(doc):
    for rel in doc.part.rels.values():
        if rel.reltype != RT.FOOTNOTES:
            continue
        part = rel.target_part
        xml = getattr(part, "element", None)
        root = xml if xml is not None else parse_xml(part.blob)
        em_ref = False
        for nota in root.findall(qn("w:footnote")):
            if nota.get(qn("w:type")):  # separadores
                continue
            for el in nota.iter(qn("w:p")):
                p = Paragraph(el, doc._body)
                fmt(p, 10, 1.0)
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        if xml is None:
            from lxml import etree
            part._blob = etree.tostring(root, xml_declaration=True,
                                        encoding="UTF-8", standalone=True)

def formatar(doc):
    avisos, nivel_ref = [], 0  # nível do título "Referências"; 0 = fora
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.top_margin = s.left_margin = Cm(3)
        s.bottom_margin = s.right_margin = Cm(2)
    for p in todos(doc):
        texto = p.text.strip()
        estilo = p.style.name.lower() if p.style is not None else ""
        titulo = estilo.startswith(("heading", "título", "title"))
        if titulo:
            m = re.search(r"(\d)$", estilo)
            nivel = int(m.group(1)) if m else 0
            if texto.lower().lstrip("0123456789. ") == "referências":
                nivel_ref = nivel or 1
            elif nivel and nivel <= nivel_ref:
                nivel_ref = 0
            fmt(p, 12, 1.5)
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(12)
        elif estilo == "source code":
            continue
        elif FONTE.match(texto):
            fmt(p, 10, 1.0)
        elif TITULO_IL.match(texto) or estilo in ("table caption", "image caption"):
            fmt(p, 12, 1.0)
        elif nivel_ref:
            fmt(p, 12, 1.0)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf = p.paragraph_format
            pf.left_indent = pf.first_line_indent = Cm(0)
            pf.space_after = Pt(12)  # uma linha em branco
        elif estilo in QUOTE and not texto.startswith(("💡", "⚠")):
            longa = len(texto) > 230  # ~3 linhas em Arial 12 na largura de 16 cm
            fmt(p, 10 if longa else 12, 1.0 if longa else 1.5)
            pf = p.paragraph_format
            pf.left_indent, pf.first_line_indent = Cm(4 if longa else 0), Cm(0)
            pf.right_indent = Cm(0)
            pf.space_before = pf.space_after = Pt(12)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            if not longa:
                avisos.append(f"Citação curta em bloco; incorpore ao texto, entre aspas: '{texto[:50]}'")
            elif len(texto) < 300:
                avisos.append(f"Confira se a citação passa de 3 linhas: '{texto[:50]}'")
        else:
            fmt(p, 12, 1.5)
    notas(doc)
    return avisos

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("entrada")
    ap.add_argument("saida")
    ap.add_argument("--titulo", required=True)
    a = ap.parse_args()
    erro = erro_titulo(a.titulo)
    if erro:
        sys.exit("ERRO: " + erro)
    doc = Document(a.entrada)
    for aviso in formatar(doc):
        print("AVISO:", aviso)
    doc.save(a.saida)
    print("OK:", a.saida)

if __name__ == "__main__":
    main()
