#!/usr/bin/env python3
"""
research_log.py — gerencia o estado compartilhado da pesquisa (research_log.json)
para a skill-artigo. Escopo menor que o de uma tese: 1 a 3 subtemas, cada um com
piso de 2-4 fontes validadas (configurável via search_tracker.py).

Este módulo NÃO decide conteúdo (query a buscar, se uma fonte é idônea, quantos
subtemas o artigo precisa, etc.) — isso é sempre julgamento do LLM/agente. Ele só
registra o que já foi decidido, para que os outros scripts (search_tracker,
citation_checker, reference_formatter, docx_builder) possam auditar e formatar de
forma determinística.

Uso via CLI:
  python research_log.py init --log research_log.json --recorte "..." --idioma ptbr|ptbr+en \
      --subtemas "subtema1,subtema2"
  python research_log.py add-busca --log research_log.json --subtema subtema1 --idioma pt|en --query "..."
  python research_log.py add-fonte --log research_log.json --subtema subtema1 \
      --autor "SILVA, J." --ano 2023 --titulo "..." --veiculo "..." --tipo artigo \
      --url "..." [--doi "..."] [--volume 10] [--numero 2] [--paginas "1-15"] \
      [--editora "..."] [--local "..."] [--edicao 2] [--instituicao "..."] \
      [--organizadores "..."] [--acessado-em "2026-12-28"] \
      [--data-publicacao "2026-12-20"] [--lido]
  python research_log.py show --log research_log.json

Para vários autores, separe com ';' no campo --autor (ex.:
"SILVA, João; SANTOS, Ana"). Os campos opcionais de metadados alimentam o
reference_formatter.py (volume, número, páginas, DOI, editora, local, edição,
instituição, organizadores, data de acesso e data de publicação).
"""
import argparse
import json
import sys
from pathlib import Path

TIPOS_FONTE_VALIDOS = ["artigo", "tese", "dissertacao", "livro", "capitulo", "site", "revisao"]


def _subtema_vazio():
    return {"buscas_ptbr": [], "buscas_en": [], "fontes_validadas": []}


def novo_log(recorte: str, idioma: str, subtemas) -> dict:
    if idioma not in ("ptbr", "ptbr+en"):
        raise ValueError("idioma deve ser 'ptbr' ou 'ptbr+en'")
    if not subtemas:
        raise ValueError("informe ao menos 1 subtema (máximo recomendado: 3, escopo de artigo)")
    return {
        "recorte": recorte,
        "idioma": idioma,
        "subtemas": {s: _subtema_vazio() for s in subtemas},
    }


def carregar(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} não existe ainda — rode 'init' primeiro para criar o research_log."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def salvar(path: Path, log: dict) -> None:
    path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")


def _garantir_subtema(log: dict, subtema: str) -> None:
    if subtema not in log["subtemas"]:
        log["subtemas"][subtema] = _subtema_vazio()


def add_busca(log: dict, subtema: str, idioma: str, query: str) -> dict:
    if idioma not in ("pt", "en"):
        raise ValueError("idioma da busca deve ser 'pt' ou 'en'")
    _garantir_subtema(log, subtema)
    chave = "buscas_ptbr" if idioma == "pt" else "buscas_en"
    log["subtemas"][subtema][chave].append(query)
    return log


def add_fonte(log: dict, subtema: str, autor: str, ano, titulo: str, veiculo: str,
              tipo: str, url: str = "", lido: bool = True, *,
              doi: str = "", volume: str = "", numero: str = "", paginas: str = "",
              editora: str = "", local: str = "", edicao: str = "",
              instituicao: str = "", organizadores: str = "",
              acessado_em: str = "", data_publicacao: str = "") -> dict:
    if tipo not in TIPOS_FONTE_VALIDOS:
        raise ValueError(f"tipo deve ser um de: {', '.join(TIPOS_FONTE_VALIDOS)}")
    _garantir_subtema(log, subtema)
    fonte = {
        "autor": autor, "ano": ano, "titulo": titulo, "veiculo": veiculo,
        "tipo": tipo, "url": url, "lido": bool(lido),
    }
    metadados = {
        "doi": doi, "volume": volume, "numero": numero, "paginas": paginas,
        "editora": editora, "local": local, "edicao": edicao,
        "instituicao": instituicao, "organizadores": organizadores,
        "acessado_em": acessado_em, "data_publicacao": data_publicacao,
    }
    for chave, valor in metadados.items():
        if valor is not None and str(valor).strip():
            fonte[chave] = str(valor).strip()
    log["subtemas"][subtema]["fontes_validadas"].append(fonte)
    return log


def todas_fontes(log: dict):
    """Retorna todas as fontes validadas de todos os subtemas, com o subtema anexado."""
    out = []
    for subtema, dados in log["subtemas"].items():
        for f in dados["fontes_validadas"]:
            out.append({**f, "subtema": subtema})
    return out


def _cli():
    p = argparse.ArgumentParser(description="Gerencia o research_log.json compartilhado")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Cria um novo research_log.json")
    p_init.add_argument("--log", required=True, type=Path)
    p_init.add_argument("--recorte", required=True)
    p_init.add_argument("--idioma", required=True, choices=["ptbr", "ptbr+en"])
    p_init.add_argument("--subtemas", required=True,
                         help="1 a 3 subtemas separados por vírgula, ex.: 'metodo,resultados'")

    p_busca = sub.add_parser("add-busca", help="Registra uma busca realizada")
    p_busca.add_argument("--log", required=True, type=Path)
    p_busca.add_argument("--subtema", required=True)
    p_busca.add_argument("--idioma", required=True, choices=["pt", "en"])
    p_busca.add_argument("--query", required=True)

    p_fonte = sub.add_parser("add-fonte", help="Registra uma fonte validada")
    p_fonte.add_argument("--log", required=True, type=Path)
    p_fonte.add_argument("--subtema", required=True)
    p_fonte.add_argument("--autor", required=True, help="Formato: SOBRENOME, Nome")
    p_fonte.add_argument("--ano", required=True)
    p_fonte.add_argument("--titulo", required=True)
    p_fonte.add_argument("--veiculo", required=True, help="Periódico, editora, repositório etc.")
    p_fonte.add_argument("--tipo", required=True, choices=TIPOS_FONTE_VALIDOS)
    p_fonte.add_argument("--url", default="")
    p_fonte.add_argument("--doi", default="", help="DOI da fonte (com ou sem https://doi.org/)")
    p_fonte.add_argument("--volume", default="")
    p_fonte.add_argument("--numero", default="")
    p_fonte.add_argument("--paginas", default="", help="Faixa de páginas, ex.: 12-25")
    p_fonte.add_argument("--editora", default="")
    p_fonte.add_argument("--local", default="", help="Local de publicação (cidade)")
    p_fonte.add_argument("--edicao", default="")
    p_fonte.add_argument("--instituicao", default="", help="Instituição (tese/dissertação)")
    p_fonte.add_argument("--organizadores", default="", help="Organizadores de livro/capítulo, separados por ';'")
    p_fonte.add_argument("--acessado-em", default="", help="Data de acesso à URL, ex.: 2026-12-28")
    p_fonte.add_argument("--data-publicacao", default="", help="Data de publicação (para sites), ex.: 2026-12-20")
    p_fonte.add_argument("--lido", action="store_true", default=True)
    p_fonte.add_argument("--nao-lido", dest="lido", action="store_false")

    p_show = sub.add_parser("show", help="Imprime o log atual formatado")
    p_show.add_argument("--log", required=True, type=Path)

    args = p.parse_args()

    if args.cmd == "init":
        if args.log.exists():
            print(f"AVISO: {args.log} já existe — nada foi sobrescrito.", file=sys.stderr)
            sys.exit(1)
        subtemas = [s.strip() for s in args.subtemas.split(",") if s.strip()]
        if len(subtemas) > 3:
            print("AVISO: mais de 3 subtemas foge do escopo de um artigo — considere um "
                  "recorte mais estreito ou dividir em mais de um artigo.", file=sys.stderr)
        log = novo_log(args.recorte, args.idioma, subtemas)
        salvar(args.log, log)
        print(f"research_log criado em {args.log} com subtemas: {', '.join(subtemas)}")
        return

    if args.cmd == "add-busca":
        log = carregar(args.log)
        add_busca(log, args.subtema, args.idioma, args.query)
        salvar(args.log, log)
        print(f"Busca registrada em '{args.subtema}' ({args.idioma}): {args.query}")
        return

    if args.cmd == "add-fonte":
        log = carregar(args.log)
        add_fonte(log, args.subtema, args.autor, args.ano, args.titulo,
                   args.veiculo, args.tipo, args.url, args.lido,
                   doi=args.doi, volume=args.volume, numero=args.numero,
                   paginas=args.paginas, editora=args.editora, local=args.local,
                   edicao=args.edicao, instituicao=args.instituicao,
                   organizadores=args.organizadores, acessado_em=args.acessado_em,
                   data_publicacao=args.data_publicacao)
        salvar(args.log, log)
        print(f"Fonte registrada em '{args.subtema}': {args.autor} ({args.ano})")
        return

    if args.cmd == "show":
        log = carregar(args.log)
        print(json.dumps(log, ensure_ascii=False, indent=2))
        return


if __name__ == "__main__":
    _cli()
