#!/usr/bin/env python3
"""
reference_formatter.py — formata a lista de fontes_validadas do research_log.json
em referências, na norma escolhida para o periódico-alvo (ABNT NBR 6023, APA 7 ou
Vancouver — as três mais comuns em periódicos científicos brasileiros). Regra fixa
e mecânica por tipo de documento e por norma — não decide se a fonte é boa (isso já
foi validado pelo LLM/agente antes de entrar no log), só formata a string.

Campos reconhecidos em cada fonte (todos opcionais além de autor/ano/titulo/tipo):
  autor (ou autores: lista), ano, titulo, veiculo, tipo, url, doi, volume, numero,
  paginas, editora, local, edicao, instituicao, organizadores, acessado_em,
  data_publicacao, grau.
Também aceita aliases comuns em inglês (authors, title, issue, pages, publisher,
place, edition, institution, editors, accessed).

Regras de autoria:
  ABNT: até 3 autores separados por "; "; 4+ usam primeiro autor + "et al.".
  APA: até 20 autores com "&" antes do último; 21+ usam 19, "...", último.
  Vancouver: até 6 autores; 7+ usam os 6 primeiros + ", et al.".

Uso:
  python reference_formatter.py --log research_log.json --estilo abnt
  python reference_formatter.py --log research_log.json --estilo apa --out referencias.md
  python reference_formatter.py --log research_log.json --estilo vancouver --json
  python reference_formatter.py --log research_log.json --estilo abnt --data-acesso 28/12/2026
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from research_log import carregar, todas_fontes  # noqa: E402

ESTILOS_VALIDOS = ["abnt", "apa", "vancouver"]

_PARTICULAS = {
    "de", "da", "do", "das", "dos", "e", "van", "von", "vander", "der", "den",
    "del", "la", "le", "du", "des", "di",
}
_MESES_ABNT = {
    1: "jan.", 2: "fev.", 3: "mar.", 4: "abr.", 5: "maio", 6: "jun.",
    7: "jul.", 8: "ago.", 9: "set.", 10: "out.", 11: "nov.", 12: "dez.",
}


def _campo(fonte: dict, *nomes, padrao=""):
    for nome in nomes:
        valor = fonte.get(nome)
        if valor is not None and str(valor).strip():
            return str(valor).strip()
    return padrao


def _limpar_espacos(texto: str) -> str:
    return re.sub(r"\s+", " ", str(texto or "")).strip()


def _sem_ponto_final(texto: str) -> str:
    return _limpar_espacos(texto).rstrip(".").rstrip()


def _normalizar_busca(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


def _ano(fonte: dict) -> str:
    ano = _campo(fonte, "ano", "year")
    if not ano:
        data = _campo(fonte, "data_publicacao", "data")
        m = re.search(r"\d{4}", data)
        ano = m.group(0) if m else "s.d."
    return ano


def _doi_bare(valor) -> str:
    doi = str(valor or "").strip()
    if not doi:
        return ""
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi, flags=re.I)
    return doi.strip().lower()


def _doi_da_fonte(fonte: dict) -> str:
    doi = _campo(fonte, "doi", "DOI")
    if doi:
        return _doi_bare(doi)
    url = _campo(fonte, "url")
    m = re.search(r"doi\.org/(10\.[^\s?#]+)", url, re.I)
    return _doi_bare(m.group(1).rstrip(".,;)")) if m else ""


def _url_da_fonte(fonte: dict) -> str:
    return _campo(fonte, "url", "URL", "link")


def _url_e_doi(url: str, doi: str) -> bool:
    return bool(doi and url and re.search(r"doi\.org/", url, re.I)
                and _doi_bare(url).rstrip("/") == doi.rstrip("/"))


def _normalizar_data_acesso(data: str) -> str:
    data = _limpar_espacos(data)
    if not data:
        return ""
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", data)
    if m:
        ano, mes, dia = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if mes in _MESES_ABNT:
            return f"{dia} {_MESES_ABNT[mes]} {ano}"
    return data


def _data_acesso(fonte: dict, data_acesso: str = "") -> str:
    return _normalizar_data_acesso(
        _campo(fonte, "acessado_em", "accessed", "data_acesso") or data_acesso or ""
    )


def _data_publicacao(fonte: dict) -> str:
    return _campo(fonte, "data_publicacao", "data")


def _lista_autores(fonte: dict):
    """Retorna os autores como strings, aceitando 'autor', 'autores' ou 'authors'."""
    valor = None
    for chave in ("autores", "authors", "autor", "author"):
        if chave in fonte and fonte[chave]:
            valor = fonte[chave]
            break
    if not valor:
        return []
    if isinstance(valor, list):
        itens = [str(v).strip() for v in valor if str(v).strip()]
    else:
        itens = [str(valor).strip()]

    autores = []
    for item in itens:
        for parte in re.split(r"\s*(?:;|&|\n)\s*", item):
            parte = _limpar_espacos(parte)
            if parte:
                autores.append(parte)
    return autores


def _partes_autor(autor: str):
    autor = _limpar_espacos(autor)
    if "," in autor:
        sobrenome, nomes = autor.split(",", 1)
        return _limpar_espacos(sobrenome), _limpar_espacos(nomes)
    return autor, ""


def _capitalizar_nome(texto: str) -> str:
    texto = _limpar_espacos(texto)
    if not texto:
        return ""
    palavras = texto.lower().split(" ")
    resultado = []
    for i, palavra in enumerate(palavras):
        if i > 0 and palavra in _PARTICULAS:
            resultado.append(palavra)
            continue
        # capitaliza também depois de hífen e apóstrofo (D'Ávila, Silva-Neto)
        pedacos = re.split(r"([\-'’])", palavra)
        formado = []
        capitalizar_proximo = True
        for pedaco in pedacos:
            if pedaco in ("-", "'", "’"):
                formado.append(pedaco)
                capitalizar_proximo = True
            elif pedaco:
                formado.append(pedaco[0].upper() + pedaco[1:] if capitalizar_proximo else pedaco)
                capitalizar_proximo = False
        resultado.append("".join(formado))
    return " ".join(resultado)


def _iniciais(nomes: str):
    """Devolve lista de iniciais, preservando nomes compostos com hífen."""
    iniciais = []
    for token in _limpar_espacos(nomes).split(" "):
        if not token:
            continue
        if token.lower() in _PARTICULAS:
            continue
        partes = [p for p in re.split(r"[-–—]", token) if p]
        letras = []
        for parte in partes:
            m = re.search(r"[A-Za-zÀ-ÿ]", parte)
            if m:
                letras.append(m.group(0).upper())
        if letras:
            iniciais.append(letras)
    return iniciais


def _iniciais_apa(nomes: str) -> str:
    blocos = []
    for letras in _iniciais(nomes):
        if len(letras) == 1:
            blocos.append(f"{letras[0]}.")
        else:
            blocos.append("-".join(f"{letra}." for letra in letras))
    return " ".join(blocos)


def _iniciais_vancouver(nomes: str) -> str:
    return "".join("".join(letras) for letras in _iniciais(nomes))


def _autor_abnt(autor: str) -> str:
    sobrenome, nomes = _partes_autor(autor)
    if not nomes:
        return sobrenome.upper()
    return f"{sobrenome.upper()}, {nomes}"


def _autor_apa(autor: str) -> str:
    sobrenome, nomes = _partes_autor(autor)
    if not nomes:
        return sobrenome
    sobrenome_fmt = _capitalizar_nome(sobrenome)
    iniciais = _iniciais_apa(nomes)
    return f"{sobrenome_fmt}, {iniciais}".rstrip(", ")


def _autor_vancouver(autor: str) -> str:
    sobrenome, nomes = _partes_autor(autor)
    if not nomes:
        return sobrenome
    sobrenome_fmt = _capitalizar_nome(sobrenome)
    iniciais = _iniciais_vancouver(nomes)
    return f"{sobrenome_fmt} {iniciais}".strip()


def _autores_formatados(fonte: dict, estilo: str) -> str:
    autores = _lista_autores(fonte)
    if not autores:
        return ""

    if estilo == "abnt":
        formatados = [_autor_abnt(a) for a in autores]
        if len(formatados) > 3:
            return f"{formatados[0]} et al"
        return "; ".join(formatados)

    if estilo == "apa":
        formatados = [_autor_apa(a) for a in autores]
        if len(formatados) == 1:
            return formatados[0]
        if len(formatados) == 2:
            return f"{formatados[0]}, & {formatados[1]}"
        if len(formatados) <= 20:
            return ", ".join(formatados[:-1]) + f", & {formatados[-1]}"
        return ", ".join(formatados[:19]) + ", ... " + formatados[-1]

    formatados = [_autor_vancouver(a) for a in autores]
    if len(formatados) > 6:
        return ", ".join(formatados[:6]) + ", et al"
    return ", ".join(formatados)


def _organizadores_abnt(bloco: str) -> str:
    autores = []
    for parte in re.split(r"\s*;\s*", bloco or ""):
        if parte.strip():
            autores.append(_autor_abnt(parte.strip()))
    if not autores:
        return ""
    return "; ".join(autores) + " (org.)"


def _organizadores_apa(bloco: str) -> str:
    nomes = []
    for parte in re.split(r"\s*;\s*", bloco or ""):
        if not parte.strip():
            continue
        sobrenome, nomes_p = _partes_autor(parte.strip())
        iniciais = _iniciais_apa(nomes_p)
        nome = f"{iniciais} {_capitalizar_nome(sobrenome)}".strip() if iniciais else _capitalizar_nome(sobrenome)
        if nome:
            nomes.append(nome)
    if not nomes:
        return ""
    if len(nomes) == 1:
        return f"{nomes[0]} (Ed.), "
    if len(nomes) == 2:
        return f"{nomes[0]} & {nomes[1]} (Eds.), "
    return ", ".join(nomes[:-1]) + f", & {nomes[-1]} (Eds.), "


def _organizadores_vancouver(bloco: str) -> str:
    nomes = []
    for parte in re.split(r"\s*;\s*", bloco or ""):
        if parte.strip():
            nomes.append(_autor_vancouver(parte.strip()))
    if not nomes:
        return ""
    sufixo = "editor" if len(nomes) == 1 else "editors"
    return ", ".join(nomes) + f", {sufixo}. "


def _paginas_sem_prefixo(fonte: dict) -> str:
    paginas = _campo(fonte, "paginas", "páginas", "pages", "page")
    paginas = re.sub(r"^(?:p\.?|pp\.?|pág\.?|pag\.?)\s*", "", paginas, flags=re.I).strip()
    return paginas


def _edicao_abnt(fonte: dict) -> str:
    edicao = _campo(fonte, "edicao", "edição", "edition")
    if not edicao:
        return ""
    if re.search(r"\bed\.?\b", edicao, re.I):
        return edicao if edicao.endswith(".") else edicao + "."
    return f"{edicao}. ed."


def _online_abnt(fonte: dict, data_acesso: str = "") -> str:
    partes = []
    doi = _doi_da_fonte(fonte)
    url = _url_da_fonte(fonte)
    if doi:
        partes.append(f"DOI: {doi}.")
    if url and not _url_e_doi(url, doi):
        data = _data_acesso(fonte, data_acesso)
        if data:
            partes.append(f"Disponível em: {url}. Acesso em: {data}.")
        else:
            partes.append(f"Disponível em: {url}.")
    return " ".join(partes)


def _online_apa(fonte: dict) -> str:
    doi = _doi_da_fonte(fonte)
    url = _url_da_fonte(fonte)
    if doi:
        return f"https://doi.org/{doi}."
    if url:
        return f"{url}."
    return ""


def _online_vancouver(fonte: dict, data_acesso: str = "") -> str:
    doi = _doi_da_fonte(fonte)
    url = _url_da_fonte(fonte)
    if doi:
        return f"doi: {doi}."
    if url:
        data = _data_acesso(fonte, data_acesso)
        if data:
            return f"Available from: {url}. Acesso em: {data}."
        return f"Available from: {url}."
    return ""


def _juntar(*partes) -> str:
    return " ".join(p.strip() for p in partes if p and p.strip())


def _publicacao_local_editora_abnt(fonte: dict, editora_padrao: str = "") -> str:
    editora = _campo(fonte, "editora", "publisher") or editora_padrao
    local = _campo(fonte, "local", "place", "cidade")
    ano = _ano(fonte)
    if local and editora:
        return f"{local}: {editora}, {ano}"
    if editora:
        return f"{editora}, {ano}"
    if local:
        return f"{local}, {ano}"
    return ano


def _publicacao_local_editora_vancouver(fonte: dict, editora_padrao: str = "") -> str:
    editora = _campo(fonte, "editora", "publisher") or editora_padrao
    local = _campo(fonte, "local", "place", "cidade")
    ano = _ano(fonte)
    if local and editora:
        return f"{local}: {editora}; {ano}"
    if editora:
        return f"{editora}; {ano}"
    if local:
        return f"{local}; {ano}"
    return str(ano)


# --------------------------------------------------------- templates ----

def _formatar_artigo_abnt(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "abnt")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    veiculo = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "venue", "journal"))
    partes = []
    if veiculo:
        partes.append(veiculo)
    volume = _campo(fonte, "volume", "vol")
    numero = _campo(fonte, "numero", "número", "issue", "number")
    paginas = _paginas_sem_prefixo(fonte)
    if volume:
        partes.append(f"v. {volume}")
    if numero:
        partes.append(f"n. {numero}")
    if paginas:
        partes.append(f"p. {paginas}")
    partes.append(_ano(fonte))
    publicacao = ", ".join(partes)
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo}. {publicacao}."
    return _juntar(base, _online_abnt(fonte, data_acesso))


def _formatar_artigo_apa(fonte: dict) -> str:
    autores = _autores_formatados(fonte, "apa")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    veiculo = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "venue", "journal"))
    ano = _ano(fonte)
    volume = _campo(fonte, "volume", "vol")
    numero = _campo(fonte, "numero", "número", "issue", "number")
    paginas = _paginas_sem_prefixo(fonte)

    info = veiculo
    if volume:
        info += f", {volume}" if info else volume
        if numero:
            info += f"({numero})"
    elif numero:
        info += f", ({numero})" if info else f"({numero})"
    if paginas:
        info += f", {paginas}" if info else paginas
    if info:
        info += "."

    inicio = f"{autores} ({ano}). " if autores else f"({ano}). "
    base = f"{inicio}{titulo}."
    if info:
        base += f" {info}"
    return _juntar(base, _online_apa(fonte))


def _formatar_artigo_vancouver(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "vancouver")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    veiculo = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "venue", "journal"))
    ano = _ano(fonte)
    volume = _campo(fonte, "volume", "vol")
    numero = _campo(fonte, "numero", "número", "issue", "number")
    paginas = _paginas_sem_prefixo(fonte)

    pub = str(ano)
    if volume:
        pub += f";{volume}"
        if numero:
            pub += f"({numero})"
    elif numero:
        pub += f";({numero})"
    if paginas:
        pub += f":{paginas}"

    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo}."
    if veiculo:
        base += f" {veiculo}."
    base += f" {pub}."
    return _juntar(base, _online_vancouver(fonte, data_acesso))


def _formatar_livro_abnt(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "abnt")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    edicao = _edicao_abnt(fonte)
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo}."
    if edicao:
        base += f" {edicao}"
    publicado = _publicacao_local_editora_abnt(fonte, _campo(fonte, "veiculo", "veículo"))
    base += f" {publicado}."
    return _juntar(base, _online_abnt(fonte, data_acesso))


def _formatar_livro_apa(fonte: dict) -> str:
    autores = _autores_formatados(fonte, "apa")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    ano = _ano(fonte)
    edicao = _edicao_abnt(fonte)
    editora = _sem_ponto_final(_campo(fonte, "editora", "publisher") or _campo(fonte, "veiculo", "veículo"))
    inicio = f"{autores} ({ano}). " if autores else f"({ano}). "
    base = f"{inicio}{titulo}"
    if edicao:
        base += f" ({edicao})"
    base += "."
    if editora:
        base += f" {editora}."
    return _juntar(base, _online_apa(fonte))


def _formatar_livro_vancouver(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "vancouver")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    edicao = _edicao_abnt(fonte)
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo}."
    if edicao:
        base += f" {edicao}"
    publicado = _publicacao_local_editora_vancouver(fonte, _campo(fonte, "veiculo", "veículo"))
    base += f" {publicado}."
    return _juntar(base, _online_vancouver(fonte, data_acesso))


def _formatar_capitulo_abnt(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "abnt")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    livro = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "titulo_livro", "book_title"))
    organizadores = _organizadores_abnt(_campo(fonte, "organizadores", "editores", "editors"))
    edicao = _edicao_abnt(fonte)
    paginas = _paginas_sem_prefixo(fonte)
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo}. In: "
    if organizadores:
        base += f"{organizadores}. "
    base += f"{livro or '[Título do livro]'}."
    if edicao:
        base += f" {edicao}"
    publicado = _publicacao_local_editora_abnt(fonte)
    base += f" {publicado}."
    if paginas:
        base += f" p. {paginas}."
    return _juntar(base, _online_abnt(fonte, data_acesso))


def _formatar_capitulo_apa(fonte: dict) -> str:
    autores = _autores_formatados(fonte, "apa")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    livro = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "titulo_livro", "book_title")) or "[Título do livro]"
    organizadores = _organizadores_apa(_campo(fonte, "organizadores", "editores", "editors"))
    paginas = _paginas_sem_prefixo(fonte)
    editora = _sem_ponto_final(_campo(fonte, "editora", "publisher"))
    ano = _ano(fonte)
    inicio = f"{autores} ({ano}). " if autores else f"({ano}). "
    base = f"{inicio}{titulo}. In {organizadores}{livro}"
    if paginas:
        base += f" (pp. {paginas})"
    base += "."
    if editora:
        base += f" {editora}."
    return _juntar(base, _online_apa(fonte))


def _formatar_capitulo_vancouver(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "vancouver")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    livro = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "titulo_livro", "book_title")) or "[Título do livro]"
    organizadores = _organizadores_vancouver(_campo(fonte, "organizadores", "editores", "editors"))
    edicao = _edicao_abnt(fonte)
    paginas = _paginas_sem_prefixo(fonte)
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo}. In: {organizadores}{livro}."
    if edicao:
        base += f" {edicao}"
    publicado = _publicacao_local_editora_vancouver(fonte)
    base += f" {publicado}."
    if paginas:
        base += f" p. {paginas}."
    return _juntar(base, _online_vancouver(fonte, data_acesso))


def _formatar_tese_abnt(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "abnt")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    ano = _ano(fonte)
    rotulo = "Tese" if _campo(fonte, "tipo") == "tese" else "Dissertação"
    grau = _campo(fonte, "grau") or ("Doutorado" if rotulo == "Tese" else "Mestrado")
    instituicao = _campo(fonte, "instituicao", "instituição", "institution") or _campo(fonte, "veiculo", "veículo")
    local = _campo(fonte, "local", "place", "cidade")
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo}. {ano}. {rotulo} ({grau}) – {instituicao or '[Instituição]'}"
    if local:
        base += f", {local}"
    base += "."
    return _juntar(base, _online_abnt(fonte, data_acesso))


def _formatar_tese_apa(fonte: dict) -> str:
    autores = _autores_formatados(fonte, "apa")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    ano = _ano(fonte)
    tipo = _campo(fonte, "tipo")
    grau = "Doctoral dissertation" if tipo == "tese" else "Master's thesis"
    instituicao = _sem_ponto_final(_campo(fonte, "instituicao", "instituição", "institution") or _campo(fonte, "veiculo", "veículo"))
    inicio = f"{autores} ({ano}). " if autores else f"({ano}). "
    base = f"{inicio}{titulo} [{grau}"
    if instituicao:
        base += f", {instituicao}"
    base += "]."
    return _juntar(base, _online_apa(fonte))


def _formatar_tese_vancouver(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "vancouver")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    tipo = _campo(fonte, "tipo")
    grau = "tese" if tipo == "tese" else "dissertação"
    instituicao = _sem_ponto_final(_campo(fonte, "instituicao", "instituição", "institution") or _campo(fonte, "veiculo", "veículo"))
    local = _campo(fonte, "local", "place", "cidade")
    ano = _ano(fonte)
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo} [{grau}]. "
    if local and instituicao:
        base += f"{local}: {instituicao}; {ano}."
    elif instituicao:
        base += f"{instituicao}; {ano}."
    elif local:
        base += f"{local}; {ano}."
    else:
        base += f"{ano}."
    return _juntar(base, _online_vancouver(fonte, data_acesso))


def _formatar_site_abnt(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "abnt")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    veiculo = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "venue"))
    ano = _ano(fonte)
    data_pub = _normalizar_data_acesso(_data_publicacao(fonte)) or ano
    inicio = f"{autores}. " if autores else ""
    publicacao = f"{veiculo}, {data_pub}" if veiculo else data_pub
    base = f"{inicio}{titulo}. {publicacao}."
    return _juntar(base, _online_abnt(fonte, data_acesso))


def _formatar_site_apa(fonte: dict) -> str:
    autores = _autores_formatados(fonte, "apa")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    veiculo = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "venue"))
    ano = _ano(fonte)
    inicio = f"{autores} ({ano}). " if autores else f"({ano}). "
    base = f"{inicio}{titulo}."
    if veiculo:
        base += f" {veiculo}."
    return _juntar(base, _online_apa(fonte))


def _formatar_site_vancouver(fonte: dict, data_acesso: str = "") -> str:
    autores = _autores_formatados(fonte, "vancouver")
    titulo = _sem_ponto_final(_campo(fonte, "titulo", "título", "title")) or "[Título]"
    veiculo = _sem_ponto_final(_campo(fonte, "veiculo", "veículo", "venue"))
    ano = _ano(fonte)
    inicio = f"{autores}. " if autores else ""
    base = f"{inicio}{titulo} [Internet]."
    if veiculo:
        base += f" {veiculo}; {ano}."
    else:
        base += f" {ano}."
    return _juntar(base, _online_vancouver(fonte, data_acesso))


_FORMATADORES = {
    "abnt": {
        "artigo": _formatar_artigo_abnt,
        "revisao": _formatar_artigo_abnt,
        "livro": _formatar_livro_abnt,
        "capitulo": _formatar_capitulo_abnt,
        "tese": _formatar_tese_abnt,
        "dissertacao": _formatar_tese_abnt,
        "site": _formatar_site_abnt,
    },
    "apa": {
        "artigo": _formatar_artigo_apa,
        "revisao": _formatar_artigo_apa,
        "livro": _formatar_livro_apa,
        "capitulo": _formatar_capitulo_apa,
        "tese": _formatar_tese_apa,
        "dissertacao": _formatar_tese_apa,
        "site": _formatar_site_apa,
    },
    "vancouver": {
        "artigo": _formatar_artigo_vancouver,
        "revisao": _formatar_artigo_vancouver,
        "livro": _formatar_livro_vancouver,
        "capitulo": _formatar_capitulo_vancouver,
        "tese": _formatar_tese_vancouver,
        "dissertacao": _formatar_tese_vancouver,
        "site": _formatar_site_vancouver,
    },
}


def formatar_fonte(fonte: dict, estilo: str, data_acesso: str = "") -> str:
    if estilo not in _FORMATADORES:
        raise ValueError(f"estilo deve ser um de: {', '.join(ESTILOS_VALIDOS)}")
    tipo = _campo(fonte, "tipo").lower() or "site"
    formatador = _FORMATADORES[estilo].get(tipo, _FORMATADORES[estilo]["site"])
    if estilo == "apa":
        return formatador(fonte)
    return formatador(fonte, data_acesso)


def _chave_ordenacao(fonte: dict):
    autores = _lista_autores(fonte)
    primeiro = _partes_autor(autores[0])[0] if autores else ""
    return (
        _normalizar_busca(primeiro),
        _normalizar_busca(_ano(fonte)),
        _normalizar_busca(_campo(fonte, "titulo", "título", "title")),
    )


def gerar_lista_referencias(log: dict, estilo: str = "abnt", data_acesso: str = ""):
    if estilo not in ESTILOS_VALIDOS:
        raise ValueError(f"estilo deve ser um de: {', '.join(ESTILOS_VALIDOS)}")
    fontes = todas_fontes(log)
    formatadas = [(f, formatar_fonte(f, estilo, data_acesso=data_acesso)) for f in fontes]
    formatadas.sort(key=lambda par: _chave_ordenacao(par[0]))
    return [texto for _, texto in formatadas]


def _cli():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Formata referências a partir do research_log")
    ap.add_argument("--log", required=True, type=Path)
    ap.add_argument("--estilo", choices=ESTILOS_VALIDOS, default="abnt")
    ap.add_argument("--out", type=Path, help="se informado, grava a lista formatada nesse arquivo")
    ap.add_argument("--data-acesso", default="", help="data de acesso para fontes com URL (ex.: 28/12/2026 ou 2026-12-28)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    log = carregar(args.log)
    referencias = gerar_lista_referencias(log, args.estilo, data_acesso=args.data_acesso)

    saida = json.dumps(referencias, ensure_ascii=False, indent=2) if args.json else "\n\n".join(referencias)

    if args.out:
        args.out.write_text(saida + "\n", encoding="utf-8")
        print(f"{len(referencias)} referências ({args.estilo}) gravadas em {args.out}")
    else:
        print(saida)


if __name__ == "__main__":
    _cli()
