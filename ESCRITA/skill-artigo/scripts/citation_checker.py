#!/usr/bin/env python3
"""
citation_checker.py — extrai citações autor-data do rascunho e cruza contra as
fontes validadas no research_log.json. Mecaniza a etapa 7 do fluxo (validar antes
de redigir): não julga se uma citação está bem empregada no argumento (isso é do
LLM), só verifica se ela tem lastro em uma fonte de fato validada — pega o caso
clássico de referência inventada "de memória".

Cobertura:
- Citações autor-data entre parênteses, com maiúsculas ou title case:
  (Silva, 2020), (SILVA, 2020), (SILVA; SANTOS, 2020), (Silva & Santos, 2020),
  (Silva, Santos e Oliveira, 2020), (Silva et al., 2020), localizadores
  (Silva, 2020, p. 12) e múltiplas obras: (Silva, 2020; Santos, 2021).
- Citações narrativas: Silva (2020), SILVA (2020), Silva e Santos (2020),
  Silva et al. (2020), Segundo Silva (2020), com localizador opcional.
- Múltiplos autores: a obra é considerada com lastro se ao menos um dos autores
  citados corresponder a uma fonte validada do mesmo ano. Coautores sem
  correspondência no log geram aviso (não órfã), pois o log costuma registrar
  apenas o primeiro autor.
- NÃO cobre Vancouver numérico ([1], [1,2], [1-3]): esses padrões são detectados
  e avisados explicitamente, mas não há resolução automática número -> referência.

Códigos de saída:
  0 = ao menos uma citação autor-data verificada, nenhuma órfã e nenhuma citação
      numérica não suportada detectada;
  1 = há citação(ões) órfã(s);
  2 = resultado não verificado: nenhuma citação autor-data reconhecida ou
      presença de citação numérica (Vancouver) sem cobertura automática.

Uso:
  python citation_checker.py --draft rascunho.md --log research_log.json
  python citation_checker.py --draft rascunho.md --log research_log.json --json
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from research_log import carregar, todas_fontes  # noqa: E402

_PARTICULAS_NOME = r"de|da|do|das|dos|van|von|vander|der|den|del|la|le|du|des|di"
_NOME = (
    rf"[A-ZÀ-Ý][\w'’\-]*"
    rf"(?:\s+(?:{_PARTICULAS_NOME})\s+[A-ZÀ-Ý][\w'’\-]*)*"
)
_ITEM_AUTOR = rf"(?:{_NOME}|(?i:et\s+al\.?))"
_SEP_AUTOR = r"(?:\s*[,;&]\s*|\s+(?i:e|and)\s+|\s+)"

# Nomes imediatamente antes de "(ano)" em citação narrativa.
RE_SUFIXO_AUTORES = re.compile(
    rf"(?<![\w'’\-])(?P<autores>{_ITEM_AUTOR}(?:{_SEP_AUTOR}{_ITEM_AUTOR})*)\s*$"
)
RE_PARENTESES = re.compile(r"\(([^()]*)\)")
RE_ANO_NARRATIVO = re.compile(
    r"\(\s*(?P<ano>\d{4}[a-z]?)"
    r"(?:\s*,\s*(?:p\.|pp\.|pág\.|pag\.)\s*\d+(?:\s*[-–—]\s*\d+)?\s*)?\)",
    re.IGNORECASE,
)
RE_FIM_ANO = re.compile(
    r"^(?P<prefixo>.*?),\s*(?P<ano>\d{4}[a-z]?)"
    r"(?:\s*,\s*(?:p\.|pp\.|pág\.|pag\.)\s*\d+(?:\s*[-–—]\s*\d+)?\s*)?$",
    re.IGNORECASE | re.DOTALL,
)
RE_PREFIXO_DISCURSO = re.compile(
    r"^(?:(?:de\s+acordo\s+com|according\s+to|segundo|conforme|ver|see|cf\.?|"
    r"apud|e\.\s*g\.?|i\.\s*e\.?|in|the|em|no|na|nos|nas)\s*,?\s*)+",
    re.IGNORECASE,
)
RE_CITACAO_NUMERICA = re.compile(r"\[\s*\d+(?:\s*[-–—,;]\s*\d+)*\s*\]")

_STOPWORDS_AUTOR = {
    "E", "AND", "&", "ET", "AL", "ET AL", "VER", "SEE", "CF", "APUD",
    "SEGUNDO", "CONFORME", "IN", "THE", "EM", "NO", "NA", "NOS", "NAS",
    "A", "O", "AS", "OS", "UM", "UMA",
}


def _normaliza(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().upper()


def _separar_autores(bloco: str):
    """Separa um bloco de autores em sobrenomes normalizados."""
    bloco = RE_PREFIXO_DISCURSO.sub("", bloco.strip())
    bloco = re.sub(r"\bet\s+al\.?", " ", bloco, flags=re.IGNORECASE)
    partes = re.split(r"\s*(?:;|&|,)\s*|\s+(?:e|and)\s+", bloco, flags=re.IGNORECASE)

    autores = []
    for parte in partes:
        parte = parte.strip(" \t\r\n.,;:&")
        if not parte or any(ch.isdigit() for ch in parte):
            continue
        autor = _normaliza(parte)
        if not autor or autor in _STOPWORDS_AUTOR:
            continue
        if not any(ch.isalpha() for ch in autor):
            continue
        if autor not in autores:
            autores.append(autor)
    return autores


def _parse_grupo_parentetico(conteudo: str):
    """Extrai uma ou mais obras de um parêntese, separando autores de obras."""
    partes = [p.strip() for p in conteudo.split(";") if p.strip()]
    if not partes:
        return []

    refs = []
    pendentes = []
    for parte in partes:
        m = RE_FIM_ANO.match(parte)
        if not m:
            pendentes.append(parte)
            continue

        # "SILVA; SANTOS, 2020": os segmentos sem ano são autores da mesma obra.
        bloco = "; ".join(pendentes + [m.group("prefixo")]) if pendentes else m.group("prefixo")
        pendentes = []
        autores = _separar_autores(bloco)
        if autores:
            refs.append({"autores": autores, "ano": m.group("ano"), "tipo": "parentetica"})
    return refs


def extrair_referencias_citadas(texto: str):
    """Retorna obras citadas com autores, ano, tipo e posição no texto."""
    refs = []

    for m in RE_PARENTESES.finditer(texto):
        conteudo = m.group(1)
        if not re.search(r"\d{4}", conteudo):
            continue
        for ref in _parse_grupo_parentetico(conteudo):
            refs.append({**ref, "posicao": m.start()})

    for m in RE_ANO_NARRATIVO.finditer(texto):
        inicio_ano = m.start()
        prefixo = texto[max(0, inicio_ano - 240):inicio_ano]
        m_autores = RE_SUFIXO_AUTORES.search(prefixo)
        if not m_autores:
            continue
        bloco = m_autores.group("autores")
        autores = _separar_autores(bloco)
        if not autores:
            continue
        refs.append({
            "autores": autores,
            "ano": m.group("ano"),
            "tipo": "narrativa",
            "posicao": max(0, inicio_ano - len(bloco)),
        })

    refs.sort(key=lambda r: r["posicao"])
    return refs


def extrair_citacoes(texto: str):
    """Retorna lista de (sobrenome_normalizado, ano) encontrados no texto."""
    return [
        (autor, ref["ano"])
        for ref in extrair_referencias_citadas(texto)
        for autor in ref["autores"]
    ]


def _sobrenomes_da_fonte(fonte: dict):
    """Aceita um autor ('SOBRENOME, Nome') ou vários separados por ';' ou '&'."""
    autor = str(fonte.get("autor", ""))
    sobrenomes = []
    for parte in re.split(r"\s*(?:;|&)\s*", autor):
        parte = parte.strip()
        if not parte:
            continue
        sobrenome = _normaliza(parte.split(",", 1)[0])
        if sobrenome and sobrenome not in sobrenomes:
            sobrenomes.append(sobrenome)
    return sobrenomes


def _sobrenome_da_fonte(fonte: dict) -> str:
    sobrenomes = _sobrenomes_da_fonte(fonte)
    return sobrenomes[0] if sobrenomes else ""


def _autor_corresponde(autor: str, sobrenome_fonte: str) -> bool:
    return bool(autor and sobrenome_fonte) and (
        autor == sobrenome_fonte or autor in sobrenome_fonte or sobrenome_fonte in autor
    )


def _avisos(total_autor_data: int, numericas, autores_nao_confirmados):
    avisos = []
    if total_autor_data == 0:
        avisos.append(
            "Nenhuma citação autor-data foi detectada no texto; isso NÃO comprova "
            "que as citações estão corretas ou ausentes."
        )
    if numericas:
        exemplos = ", ".join(numericas[:5])
        avisos.append(
            f"{len(numericas)} citação(ões) numérica(s) detectada(s) ({exemplos}). "
            "O estilo Vancouver numérico ([1], [1,2], [1-3]) NÃO é suportado por "
            "este verificador; confira manualmente o mapeamento número -> referência."
        )
    if autores_nao_confirmados:
        avisos.append(
            f"{len(autores_nao_confirmados)} coautor(es) citado(s) sem correspondência "
            "no log, embora a obra tenha sido confirmada por outro autor. Confira se "
            "são coautores reais."
        )
    return avisos


def auditar_citacoes(texto: str, log: dict) -> dict:
    refs = extrair_referencias_citadas(texto)
    fontes = todas_fontes(log)
    numericas = RE_CITACAO_NUMERICA.findall(texto)

    citacoes_ok = []
    citacoes_orfas = []
    autores_nao_confirmados = []
    confirmadas = set()  # (sobrenome_da_fonte, ano)

    for ref in refs:
        ano = ref["ano"]
        fontes_do_ano = [f for f in fontes if str(f.get("ano")) == str(ano)]
        autores = ref["autores"]

        confirmados_ref = []
        for autor in autores:
            encontrado = False
            for f in fontes_do_ano:
                for sobrenome_fonte in _sobrenomes_da_fonte(f):
                    if _autor_corresponde(autor, sobrenome_fonte):
                        confirmadas.add((sobrenome_fonte, str(ano)))
                        encontrado = True
            if encontrado:
                confirmados_ref.append(autor)

        item = {
            "autor": autores[0],
            "ano": ano,
            "autores": autores,
            "tipo": ref["tipo"],
        }
        if confirmados_ref:
            citacoes_ok.append({**item, "autores_confirmados": confirmados_ref})
            for autor in autores:
                if autor not in confirmados_ref:
                    autores_nao_confirmados.append({
                        "autor": autor,
                        "ano": ano,
                        "autores_confirmados": confirmados_ref,
                    })
        else:
            citacoes_orfas.append(item)

    fontes_nao_citadas = [
        f for f in fontes
        if not any(
            (sobrenome, str(f.get("ano"))) in confirmadas
            for sobrenome in _sobrenomes_da_fonte(f)
        )
    ]

    if citacoes_orfas:
        status = "CITACOES_ORFAS"
    elif numericas:
        status = "CITACOES_NUMERICAS_NAO_SUPORTADAS"
    elif not refs:
        status = "SEM_CITACOES_AUTOR_DATA"
    else:
        status = "OK"

    return {
        "total_citacoes_no_texto": len(refs),
        "citacoes_ok": citacoes_ok,
        "citacoes_orfas": citacoes_orfas,
        "fontes_validadas_nao_citadas": [
            {"autor": f["autor"], "ano": f["ano"], "titulo": f["titulo"], "subtema": f["subtema"]}
            for f in fontes_nao_citadas
        ],
        "citacoes_numericas_detectadas": numericas,
        "total_citacoes_numericas_detectadas": len(numericas),
        "citacoes_numericas_suportadas": False,
        "autores_nao_confirmados": autores_nao_confirmados,
        "avisos": _avisos(len(refs), numericas, autores_nao_confirmados),
        "status": status,
        "conforme": status == "OK",
    }


def imprimir_relatorio(r: dict) -> None:
    print(f"Citações autor-data encontradas no texto: {r['total_citacoes_no_texto']}")

    if r.get("total_citacoes_numericas_detectadas"):
        exemplos = ", ".join(r["citacoes_numericas_detectadas"][:5])
        print(
            f"AVISO: {r['total_citacoes_numericas_detectadas']} citação(ões) numérica(s) "
            f"detectada(s) ({exemplos}). Vancouver numérico NÃO é suportado — "
            "confira manualmente o mapeamento número -> referência."
        )

    if r["citacoes_orfas"]:
        print(f"\nCITAÇÕES SEM FONTE VALIDADA CORRESPONDENTE ({len(r['citacoes_orfas'])}) — "
              f"risco de referência fabricada, confirme com busca real antes de manter:")
        for c in r["citacoes_orfas"]:
            autores = "; ".join(c.get("autores", [c["autor"]]))
            print(f"    - ({autores}, {c['ano']})")
    elif r["total_citacoes_no_texto"] > 0:
        print("Nenhuma citação órfã — todas as citações autor-data têm fonte validada correspondente.")
    else:
        print("\nAVISO: nenhuma citação autor-data foi detectada — o verificador NÃO consegue atestar conformidade.")

    if r.get("autores_nao_confirmados"):
        print(f"\nAVISO: {len(r['autores_nao_confirmados'])} coautor(es) sem correspondência no log "
              f"(obra confirmada por outro autor):")
        for item in r["autores_nao_confirmados"]:
            confirmados = "; ".join(item["autores_confirmados"])
            print(f"    - {item['autor']} ({item['ano']}) — confirmado por: {confirmados}")

    if r["fontes_validadas_nao_citadas"]:
        print(f"\nFontes validadas mas nunca citadas no texto ({len(r['fontes_validadas_nao_citadas'])}):")
        for f in r["fontes_validadas_nao_citadas"]:
            print(f"    - {f['autor']} ({f['ano']}) [{f['subtema']}] — {f['titulo']}")

    print()
    if r["status"] == "CITACOES_ORFAS":
        print("RESULTADO: NÃO redigir a versão final até resolver as citações órfãs.")
    elif r["status"] == "CITACOES_NUMERICAS_NAO_SUPORTADAS":
        print("RESULTADO: NÃO VERIFICADO — há citações numéricas (Vancouver) sem checagem automática; "
              "faça a verificação manual.")
    elif r["status"] == "SEM_CITACOES_AUTOR_DATA":
        print("RESULTADO: NÃO VERIFICADO — nenhuma citação autor-data foi reconhecida no rascunho.")
    else:
        print("RESULTADO: OK — todas as citações autor-data do rascunho têm lastro em fonte validada.")


def _cli():
    ap = argparse.ArgumentParser(
        description="Cruza citações autor-data do rascunho com fontes validadas. "
                    "Não cobre Vancouver numérico ([1], [1,2], [1-3])."
    )
    ap.add_argument("--draft", required=True, type=Path, help="arquivo .md/.txt do rascunho")
    ap.add_argument("--log", required=True, type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    texto = args.draft.read_text(encoding="utf-8")
    log = carregar(args.log)
    r = auditar_citacoes(texto, log)

    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        imprimir_relatorio(r)

    if r["citacoes_orfas"]:
        sys.exit(1)
    sys.exit(0 if r["conforme"] else 2)


if __name__ == "__main__":
    _cli()
