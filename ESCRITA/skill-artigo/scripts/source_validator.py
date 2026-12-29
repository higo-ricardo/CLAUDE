#!/usr/bin/env python3
"""
source_validator.py — validação externa das fontes do research_log.json contra
dois índices acadêmicos independentes: Crossref e OpenAlex. Não substitui a
leitura crítica da fonte (isso é do LLM/agente); serve para pegar o caso em que
uma referência foi inventada, trocada ou tem DOI/ano conflitante.

Como funciona:
- Se a fonte tem DOI (campo "doi" ou URL doi.org/...), consulta o DOI direto
  em cada índice; se o título não bater, faz busca por título como fallback.
- Sem DOI, busca pelo título (similaridade normalizada; padrão 0.90).
- Um match por busca de título exige similaridade alta; um match por DOI exige
  similaridade menor (padrão 0.70), pois o DOI já é um identificador forte.
- Compara ano (tolerância padrão 1 ano), sinaliza DOI divergente e retratação.
- Degrada com aviso se a rede/índice estiver indisponível: nunca converte erro
  de rede em "fonte fabricada".

Status por fonte:
  verificada       encontrada em >=1 índice, sem conflito de DOI/retratação
                   (confiança alta se >=2 índices e sem divergência de ano;
                   média se 1 índice ou ano divergente)
  nao_encontrada   nenhum índice disponível encontrou a fonte
  conflito         DOI informado resolve para outro título, ou nenhum índice
                   confirma o DOI informado e a busca encontra só outro DOI
                   (outro DOI em versão/preprint é aviso se o DOI for confirmado)
  retratada        fonte encontrada e marcada como retratada/removida
  nao_verificada   não foi possível consultar índices suficientes (rede/API)

Uso:
  python source_validator.py --log research_log.json
  python source_validator.py --log research_log.json --json
  python source_validator.py --log research_log.json --out relatorio.json --json
  python source_validator.py --log research_log.json --atualizar-log
  python source_validator.py --log research_log.json --strict
  python source_validator.py --log research_log.json --indices crossref,openalex \
      --limiar-titulo 0.90 --limiar-doi 0.70 --tolerancia-ano 1 --sleep 1.0

Etiqueta de rede: defina CROSSREF_MAILTO, OPENALEX_MAILTO ou
SKILL_ARTIGO_MAILTO com seu e-mail para usar o "polite pool" das APIs. Nenhuma
chave de API é necessária. Use --sleep para espaçar as consultas.

Códigos de saída (com --strict):
  0 = todas as fontes verificadas
  1 = alguma fonte não encontrada, com conflito de DOI ou retratada
  2 = validação incompleta (fonte não verificada por indisponibilidade, ou
      nenhuma fonte no log)

Sem --strict (padrão), o script é um aviso: sempre termina com 0 depois de
concluir a validação, e o relatório/codigo_saida indicam as pendências. Use
--strict para transformar o relatório em gate bloqueante.
"""
import argparse
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from research_log import carregar, salvar, todas_fontes  # noqa: E402

INDICES_VALIDOS = ("crossref", "openalex")
STATUS_BLOQUEANTES = {"nao_encontrada", "conflito", "retratada"}


# ----------------------------------------------------------- utilidades ----

def _campo(fonte: dict, *nomes, padrao=""):
    for nome in nomes:
        valor = fonte.get(nome)
        if valor is not None and str(valor).strip():
            return str(valor).strip()
    return padrao


def _normalizar_texto(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower()
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def _similaridade_titulo(a: str, b: str) -> float:
    na, nb = _normalizar_texto(a), _normalizar_texto(b)
    if not na or not nb:
        return 0.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def _titulos_compativeis(citado: str, encontrado: str, limiar: float):
    """Retorna (compatível, similaridade). Tolera subtítulo ausente de um lado."""
    ratio = _similaridade_titulo(citado, encontrado)
    if ratio >= limiar:
        return True, round(ratio, 4)
    if ":" in str(citado or "") or ":" in str(encontrado or ""):
        principal_citado = _normalizar_texto(str(citado or "").split(":", 1)[0])
        principal_encontrado = _normalizar_texto(str(encontrado or "").split(":", 1)[0])
        if principal_citado and principal_citado == principal_encontrado:
            return True, round(_similaridade_titulo(
                str(citado or "").split(":", 1)[0],
                str(encontrado or "").split(":", 1)[0],
            ), 4)
    return False, round(ratio, 4)


def _ano_int(valor):
    if valor is None:
        return None
    m = re.search(r"\b(\d{4})\b", str(valor))
    return int(m.group(1)) if m else None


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
    url = _campo(fonte, "url", "URL", "link")
    m = re.search(r"doi\.org/(10\.[^\s?#]+)", url, re.I)
    return _doi_bare(m.group(1).rstrip(".,;)")) if m else ""


def _resposta_ok(data):
    return {"disponivel": True, "data": data, "erro": None}


def _resposta_erro(erro: str):
    return {"disponivel": False, "data": [], "erro": erro}


def _http_get_json(url: str, headers: dict, timeout: float):
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ------------------------------------------------------------- clientes ----

class _BaseClient:
    nome = ""
    BASE = ""

    def __init__(self, fetcher=None, timeout: float = 15):
        self.fetcher = fetcher or _http_get_json
        self.timeout = timeout

    def _mailto(self) -> str:
        return os.environ.get("SKILL_ARTIGO_MAILTO", "").strip()

    def _headers(self) -> dict:
        mailto = self._mailto()
        ua = "skill-artigo/1.0"
        if mailto:
            ua += f" (mailto:{mailto})"
        return {"Accept": "application/json", "User-Agent": ua}

    def _get(self, url: str):
        try:
            return True, self.fetcher(url, self._headers(), self.timeout), None, None
        except urllib.error.HTTPError as exc:
            return False, None, f"HTTP {exc.code}", exc.code
        except Exception as exc:  # rede, timeout, JSON inválido etc.
            motivo = getattr(exc, "reason", None) or str(exc) or exc.__class__.__name__
            return False, None, str(motivo), None


class CrossrefClient(_BaseClient):
    nome = "crossref"
    BASE = "https://api.crossref.org/works"

    def _mailto(self) -> str:
        return (
            os.environ.get("CROSSREF_MAILTO", "").strip()
            or os.environ.get("SKILL_ARTIGO_MAILTO", "").strip()
        )

    def lookup_doi(self, doi: str):
        url = f"{self.BASE}/{urllib.parse.quote(doi, safe='/')}"
        mailto = self._mailto()
        if mailto:
            url += f"?mailto={urllib.parse.quote(mailto)}"
        ok, resp, erro, status = self._get(url)
        if not ok:
            if status == 404:
                return _resposta_ok([])
            return _resposta_erro(erro or "falha ao consultar Crossref")
        msg = (resp or {}).get("message") or {}
        data = [_normalizar_work_crossref(msg)] if msg.get("DOI") else []
        return _resposta_ok(data)

    def search(self, query: str, limit: int = 5):
        params = {
            "query.bibliographic": query,
            "rows": max(1, int(limit)),
            "select": "DOI,title,author,published,published-print,published-online,issued,container-title,type,updated-by",
        }
        mailto = self._mailto()
        if mailto:
            params["mailto"] = mailto
        url = f"{self.BASE}?{urllib.parse.urlencode(params)}"
        ok, resp, erro, _ = self._get(url)
        if not ok:
            return _resposta_erro(erro or "falha ao consultar Crossref")
        items = ((resp or {}).get("message") or {}).get("items") or []
        return _resposta_ok([_normalizar_work_crossref(w) for w in items])


class OpenAlexClient(_BaseClient):
    nome = "openalex"
    BASE = "https://api.openalex.org/works"

    def _mailto(self) -> str:
        return (
            os.environ.get("OPENALEX_MAILTO", "").strip()
            or os.environ.get("SKILL_ARTIGO_MAILTO", "").strip()
        )

    def _with_mailto(self, params: dict) -> dict:
        mailto = self._mailto()
        if mailto:
            params["mailto"] = mailto
        return params

    def lookup_doi(self, doi: str):
        url = f"{self.BASE}/doi:{urllib.parse.quote(doi, safe='/')}"
        mailto = self._mailto()
        if mailto:
            url += f"?mailto={urllib.parse.quote(mailto)}"
        ok, resp, erro, status = self._get(url)
        if not ok:
            if status == 404:
                return _resposta_ok([])
            return _resposta_erro(erro or "falha ao consultar OpenAlex")
        if "results" in (resp or {}):
            works = resp.get("results") or []
        elif (resp or {}).get("id"):
            works = [resp]
        else:
            works = []
        return _resposta_ok([_normalizar_work_openalex(w) for w in works])

    def search(self, query: str, limit: int = 5):
        params = self._with_mailto({"search": query, "per-page": max(1, int(limit))})
        url = f"{self.BASE}?{urllib.parse.urlencode(params)}"
        ok, resp, erro, _ = self._get(url)
        if not ok:
            return _resposta_erro(erro or "falha ao consultar OpenAlex")
        works = (resp or {}).get("results") or []
        return _resposta_ok([_normalizar_work_openalex(w) for w in works])


# ------------------------------------------------------- normalização ----

def _primeiro(valor):
    if isinstance(valor, list):
        return str(valor[0]) if valor else ""
    return str(valor or "")


def _ano_crossref(work: dict):
    for chave in ("published", "published-print", "published-online", "issued", "created"):
        date_parts = (work.get(chave) or {}).get("date-parts")
        if date_parts and date_parts[0] and date_parts[0][0]:
            try:
                return int(date_parts[0][0])
            except (TypeError, ValueError):
                pass
    return None


def _retraction_notices_crossref(work: dict):
    notices = []
    for update in work.get("updated-by") or []:
        tipo = str(update.get("type") or "").strip().lower()
        if tipo not in {"retraction", "withdrawal", "removal"}:
            continue
        notices.append({
            "tipo": tipo,
            "doi": _doi_bare(update.get("DOI")),
            "fonte": update.get("source") or "",
        })
    return notices


def _normalizar_work_crossref(work: dict) -> dict:
    autores = []
    for autor in work.get("author") or []:
        nome = " ".join(p for p in (autor.get("given"), autor.get("family")) if p).strip()
        if nome:
            autores.append(nome)
    notices = _retraction_notices_crossref(work)
    return {
        "title": _primeiro(work.get("title")),
        "year": _ano_crossref(work),
        "doi": _doi_bare(work.get("DOI")),
        "venue": _primeiro(work.get("container-title")),
        "authors": autores,
        "is_retracted": bool(notices),
        "retraction_notices": notices,
    }


def _normalizar_work_openalex(work: dict) -> dict:
    local = work.get("primary_location") or {}
    fonte = local.get("source") or {}
    autores = []
    for autoria in work.get("authorships") or []:
        nome = (autoria.get("author") or {}).get("display_name")
        if nome:
            autores.append(nome)
    ano = work.get("publication_year")
    try:
        ano = int(ano) if ano is not None else None
    except (TypeError, ValueError):
        ano = None
    return {
        "title": str(work.get("title") or work.get("display_name") or ""),
        "year": ano,
        "doi": _doi_bare(work.get("doi")),
        "venue": str(fonte.get("display_name") or ""),
        "authors": autores,
        "is_retracted": bool(work.get("is_retracted")),
        "retraction_notices": [],
    }


# ------------------------------------------------------- consulta/match ----

def _preencher_match(resultado: dict, item: dict, via: str, ratio: float) -> None:
    notices = item.get("retraction_notices") or []
    resultado.update({
        "disponivel": True,
        "encontrado": True,
        "via": via,
        "titulo_encontrado": item.get("title") or "",
        "similaridade_titulo": round(float(ratio), 4),
        "ano_encontrado": item.get("year"),
        "doi_encontrado": item.get("doi") or "",
        "fonte_encontrada": item.get("venue") or "",
        "retratada": bool(item.get("is_retracted") or notices),
        "retraction_notices": notices,
        "erro": None,
    })


def _melhor_candidato(titulo: str, hits: list, limiar: float):
    melhor_item, melhor_ratio, melhor_ok = None, -1.0, False
    for item in hits:
        ok, ratio = _titulos_compativeis(titulo, item.get("title") or "", limiar)
        if ratio > melhor_ratio:
            melhor_item, melhor_ratio, melhor_ok = item, ratio, ok
    return melhor_item, melhor_ratio, melhor_ok


def consultar_indice(client, fonte: dict, limiar_doi: float = 0.70,
                     limiar_titulo: float = 0.90, limite: int = 5) -> dict:
    """Consulta um cliente (Crossref/OpenAlex) para uma fonte e devolve o match."""
    resultado = {
        "indice": getattr(client, "nome", client.__class__.__name__),
        "disponivel": False,
        "encontrado": False,
        "via": None,
        "titulo_encontrado": "",
        "similaridade_titulo": 0.0,
        "ano_encontrado": None,
        "doi_encontrado": "",
        "fonte_encontrada": "",
        "retratada": False,
        "retraction_notices": [],
        "doi_divergente": False,
        "erro": None,
    }

    titulo = _campo(fonte, "titulo", "título", "title")
    doi = _doi_da_fonte(fonte)

    if doi:
        try:
            resp = client.lookup_doi(doi)
        except Exception as exc:  # cliente/fetcher inesperado não derruba a auditoria
            resultado["erro"] = str(exc) or exc.__class__.__name__
            return resultado
        if not isinstance(resp, dict) or not resp.get("disponivel"):
            resultado["erro"] = (resp or {}).get("erro") if isinstance(resp, dict) else None
            resultado["erro"] = resultado["erro"] or "índice indisponível"
            return resultado
        hits = resp.get("data") or []
        if hits:
            item = hits[0]
            if not titulo:
                _preencher_match(resultado, item, "doi", 0.0)
                return resultado
            ok, ratio = _titulos_compativeis(titulo, item.get("title") or "", limiar_doi)
            if ok:
                _preencher_match(resultado, item, "doi", ratio)
                return resultado
            resultado["disponivel"] = True
            resultado["doi_divergente"] = True
        # DOI não encontrado ou resolveu para outro título: tenta busca por título.

    if not titulo:
        resultado["erro"] = "fonte sem título para busca"
        return resultado

    try:
        resp = client.search(titulo, limite)
    except Exception as exc:
        resultado["erro"] = str(exc) or exc.__class__.__name__
        return resultado
    if not isinstance(resp, dict) or not resp.get("disponivel"):
        resultado["erro"] = (resp or {}).get("erro") if isinstance(resp, dict) else None
        resultado["erro"] = resultado["erro"] or "índice indisponível"
        return resultado

    resultado["disponivel"] = True
    melhor, ratio, ok = _melhor_candidato(titulo, resp.get("data") or [], limiar_titulo)
    if melhor is not None and ok:
        _preencher_match(resultado, melhor, "titulo", ratio)
    elif melhor is not None:
        resultado["similaridade_titulo"] = round(float(ratio), 4)
    return resultado


def _avaliar_fonte(fonte: dict, clientes, limiar_doi: float, limiar_titulo: float,
                   limite: int, tolerancia_ano: int, indice_log: int) -> dict:
    por_indice = {}
    for client in clientes:
        nome = getattr(client, "nome", client.__class__.__name__)
        por_indice[nome] = consultar_indice(client, fonte, limiar_doi, limiar_titulo, limite)

    encontrados = [n for n, r in por_indice.items() if r["encontrado"]]
    disponiveis = [n for n, r in por_indice.items() if r["disponivel"]]
    indisponiveis = [n for n in por_indice if n not in disponiveis]
    fonte_doi = _doi_da_fonte(fonte)
    ano_fonte = _ano_int(fonte.get("ano", fonte.get("year")))

    avisos = []
    doi_conflito = any(r.get("doi_divergente") for r in por_indice.values())
    for nome, r in por_indice.items():
        if r.get("doi_divergente"):
            avisos.append(
                f"DOI informado ({fonte_doi}) resolveu no {nome} para outro título."
            )

    confirmacoes_doi = [
        nome for nome, r in por_indice.items()
        if r["encontrado"] and fonte_doi and r["doi_encontrado"] == fonte_doi
    ]
    outros_doi = [
        (nome, r) for nome, r in por_indice.items()
        if r["encontrado"] and fonte_doi and r["doi_encontrado"]
        and r["doi_encontrado"] != fonte_doi
    ]
    outros_doi_ignorados = set()
    if fonte_doi and outros_doi:
        if confirmacoes_doi:
            # Um índice pode ter outra versão/preprint com DOI diferente (ex.:
            # Crossref indexando a versão SSRN de um artigo arXiv). Se o DOI
            # informado foi confirmado em algum índice, isso é aviso, não conflito.
            outros_doi_ignorados = {nome for nome, _ in outros_doi}
            for nome, r in outros_doi:
                avisos.append(
                    f"Outro DOI encontrado no {nome} para título semelhante: "
                    f"informado {fonte_doi}, encontrado {r['doi_encontrado']} "
                    "(possível outra versão/preprint)."
                )
        else:
            doi_conflito = True
            for nome, r in outros_doi:
                avisos.append(
                    f"DOI divergente no {nome}: informado {fonte_doi}, "
                    f"encontrado {r['doi_encontrado']}; nenhum índice confirmou o DOI informado."
                )

    retratada = any(r["encontrado"] and r["retratada"] for r in por_indice.values())
    if retratada:
        nomes_retratados = [n for n, r in por_indice.items() if r["encontrado"] and r["retratada"]]
        avisos.append(f"Fonte marcada como retratada/removida em: {', '.join(nomes_retratados)}.")

    anos_divergentes = []
    if ano_fonte:
        for nome in encontrados:
            if nome in outros_doi_ignorados:
                continue
            ano_encontrado = _ano_int(por_indice[nome].get("ano_encontrado"))
            if ano_encontrado and abs(ano_encontrado - ano_fonte) > tolerancia_ano:
                anos_divergentes.append((nome, ano_encontrado))
                avisos.append(
                    f"Ano divergente no {nome}: informado {ano_fonte}, encontrado {ano_encontrado}."
                )

    if indisponiveis and (encontrados or disponiveis):
        avisos.append(f"Índice(s) indisponível(is): {', '.join(indisponiveis)}.")
    elif indisponiveis and not disponiveis:
        avisos.append(f"Nenhum índice pôde ser consultado: {', '.join(indisponiveis)}.")

    if not disponiveis:
        status, confianca = "nao_verificada", "indeterminada"
    elif doi_conflito:
        status, confianca = "conflito", "baixa"
    elif retratada:
        status, confianca = "retratada", "baixa"
    elif not encontrados:
        if indisponiveis:
            status, confianca = "nao_verificada", "indeterminada"
            avisos.append(
                "Não encontrada nos índices disponíveis, mas há índice indisponível: "
                "repita a validação antes de concluir que a fonte não existe."
            )
        else:
            status, confianca = "nao_encontrada", "baixa"
            avisos.append("Não encontrada em nenhum dos índices consultados.")
    else:
        status = "verificada"
        confianca = "alta" if (len(encontrados) >= 2 and not anos_divergentes) else "media"

    doi_encontrados = [r["doi_encontrado"] for r in por_indice.values()
                       if r["encontrado"] and r["doi_encontrado"]]
    doi_confirmado = ""
    if fonte_doi and fonte_doi in doi_encontrados:
        doi_confirmado = fonte_doi
    elif doi_encontrados:
        doi_confirmado = doi_encontrados[0]

    return {
        "indice": indice_log,
        "subtema": fonte.get("subtema", ""),
        "autor": fonte.get("autor", ""),
        "ano": fonte.get("ano"),
        "titulo": fonte.get("titulo", ""),
        "tipo": fonte.get("tipo", ""),
        "doi_informado": fonte_doi,
        "doi_confirmado": doi_confirmado,
        "status": status,
        "confianca": confianca,
        "indices_encontrados": encontrados,
        "indices_indisponiveis": indisponiveis,
        "avisos": avisos,
        "detalhes": por_indice,
    }


def auditar_fontes(log: dict, clientes=None, fetcher=None, timeout: float = 15,
                   limiar_doi: float = 0.70, limiar_titulo: float = 0.90,
                   limite: int = 5, tolerancia_ano: int = 1, sleep: float = 0.0,
                   gerado_em: str = None) -> dict:
    """Valida todas as fontes do log; retorna relatório pronto para JSON/texto."""
    if clientes is None:
        clientes = [
            CrossrefClient(fetcher=fetcher, timeout=timeout),
            OpenAlexClient(fetcher=fetcher, timeout=timeout),
        ]
    fontes = todas_fontes(log)
    resultados = []
    for i, fonte in enumerate(fontes):
        resultados.append(_avaliar_fonte(
            fonte, clientes, limiar_doi, limiar_titulo, limite, tolerancia_ano, i
        ))
        if sleep and i < len(fontes) - 1:
            time.sleep(sleep)

    resumo = {
        "verificadas": sum(r["status"] == "verificada" for r in resultados),
        "nao_encontradas": sum(r["status"] == "nao_encontrada" for r in resultados),
        "retratadas": sum(r["status"] == "retratada" for r in resultados),
        "conflitos": sum(r["status"] == "conflito" for r in resultados),
        "nao_verificadas": sum(r["status"] == "nao_verificada" for r in resultados),
    }

    if not resultados:
        status_geral, codigo = "sem_fontes", 2
    elif any(r["status"] in STATUS_BLOQUEANTES for r in resultados):
        status_geral, codigo = "problemas", 1
    elif any(r["status"] == "nao_verificada" for r in resultados):
        status_geral, codigo = "incompleta", 2
    else:
        status_geral, codigo = "verificada", 0

    return {
        "gerado_em": gerado_em or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "total_fontes": len(resultados),
        "conforme": codigo == 0,
        "status_geral": status_geral,
        "codigo_saida": codigo,
        "indices": [getattr(c, "nome", c.__class__.__name__) for c in clientes],
        "resumo": resumo,
        "fontes": resultados,
    }


def anexar_validacao_ao_log(log: dict, relatorio: dict) -> dict:
    """Grava um resumo de validação em cada fonte do log (campo validacao_externa)."""
    resultados = relatorio.get("fontes") or []
    i = 0
    for dados in log.get("subtemas", {}).values():
        for fonte in dados.get("fontes_validadas", []):
            if i >= len(resultados):
                return log
            r = resultados[i]
            fonte["validacao_externa"] = {
                "status": r["status"],
                "confianca": r["confianca"],
                "indices_encontrados": r["indices_encontrados"],
                "doi_confirmado": r["doi_confirmado"],
                "avisos": r["avisos"],
                "validado_em": relatorio.get("gerado_em"),
            }
            i += 1
    return log


_LABEL_STATUS = {
    "verificada": "VERIFICADA",
    "nao_encontrada": "NAO ENCONTRADA",
    "conflito": "CONFLITO",
    "retratada": "RETRATADA",
    "nao_verificada": "NAO VERIFICADA",
    None: "SEM FONTES",
}


def _texto_relatorio(relatorio: dict) -> str:
    linhas = [
        "Validação externa de fontes acadêmicas (Crossref + OpenAlex)",
        f"Índices consultados: {', '.join(relatorio.get('indices', []))}",
        f"Total de fontes: {relatorio['total_fontes']}",
        "",
    ]
    for item in relatorio.get("fontes", []):
        label = _LABEL_STATUS.get(item["status"], item["status"].upper())
        linha = f"[{label}] {item['autor']} ({item['ano']}) — {item['status']} / {item['confianca']}"
        if item["indices_encontrados"]:
            linha += f" — encontrada em: {', '.join(item['indices_encontrados'])}"
        linhas.append(linha)
        for aviso in item.get("avisos", []):
            linhas.append(f"    - {aviso}")
    if not relatorio.get("fontes"):
        linhas.append("Nenhuma fonte no log.")

    r = relatorio["resumo"]
    linhas.extend([
        "",
        f"Resumo: {r['verificadas']} verificada(s), {r['nao_encontradas']} não encontrada(s), "
        f"{r['retratadas']} retratada(s), {r['conflitos']} conflito(s), "
        f"{r['nao_verificadas']} não verificada(s).",
        "",
    ])
    if relatorio["status_geral"] == "verificada":
        linhas.append("RESULTADO: CONFORME — todas as fontes foram verificadas externamente.")
    elif relatorio["status_geral"] == "problemas":
        linhas.append("RESULTADO: NÃO CONFORME — há fonte não encontrada, conflito de DOI ou retratação.")
    elif relatorio["status_geral"] == "incompleta":
        linhas.append("RESULTADO: NÃO VERIFICADO — há fonte sem validação externa conclusiva; repita/verifique manualmente.")
    else:
        linhas.append("RESULTADO: NÃO VERIFICADO — nenhuma fonte no log para validar.")
    return "\n".join(linhas)


def _criar_clientes(indices: str, fetcher=None, timeout: float = 15):
    solicitados = [i.strip().lower() for i in (indices or "").split(",") if i.strip()]
    desconhecidos = [i for i in solicitados if i not in INDICES_VALIDOS]
    if not solicitados or desconhecidos:
        raise ValueError(
            f"--indices deve ser uma lista de {', '.join(INDICES_VALIDOS)}; "
            f"recebido: {indices!r}"
        )
    mapa = {
        "crossref": CrossrefClient,
        "openalex": OpenAlexClient,
    }
    return [mapa[nome](fetcher=fetcher, timeout=timeout) for nome in solicitados]


def _cli():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass
    ap = argparse.ArgumentParser(
        description="Valida fontes do research_log contra Crossref e OpenAlex"
    )
    ap.add_argument("--log", required=True, type=Path)
    ap.add_argument("--indices", default="crossref,openalex",
                    help="índices separados por vírgula (padrão: crossref,openalex)")
    ap.add_argument("--limiar-titulo", type=float, default=0.90,
                    help="similaridade mínima para match por busca de título (padrão: 0.90)")
    ap.add_argument("--limiar-doi", type=float, default=0.70,
                    help="similaridade mínima de título quando o match veio por DOI (padrão: 0.70)")
    ap.add_argument("--tolerancia-ano", type=int, default=1)
    ap.add_argument("--limite", type=int, default=5, help="resultados por busca de título")
    ap.add_argument("--timeout", type=float, default=15, help="timeout HTTP em segundos")
    ap.add_argument("--sleep", type=float, default=1.0,
                    help="pausa entre fontes para respeitar as APIs (padrão: 1.0s)")
    ap.add_argument("--out", type=Path, help="grava o relatório nesse arquivo")
    ap.add_argument("--atualizar-log", action="store_true",
                    help="grava o resumo validacao_externa em cada fonte do log")
    ap.add_argument("--strict", action="store_true",
                    help="retorna código não zero para problemas (1) ou validação incompleta/sem fontes (2); sem isso é aviso")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        clientes = _criar_clientes(args.indices, timeout=args.timeout)
    except ValueError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        sys.exit(2)

    log = carregar(args.log)
    relatorio = auditar_fontes(
        log, clientes=clientes,
        limiar_doi=args.limiar_doi, limiar_titulo=args.limiar_titulo,
        limite=args.limite, tolerancia_ano=args.tolerancia_ano, sleep=args.sleep,
    )

    saida = json.dumps(relatorio, ensure_ascii=False, indent=2) if args.json else _texto_relatorio(relatorio)

    if args.out:
        args.out.write_text(saida + "\n", encoding="utf-8")
        print(f"Relatório de validação gravado em {args.out}", file=sys.stderr)

    if args.atualizar_log:
        anexar_validacao_ao_log(log, relatorio)
        salvar(args.log, log)
        print(f"Log atualizado com validacao_externa em {args.log}", file=sys.stderr)

    if not args.out:
        print(saida)

    if not args.strict and relatorio["codigo_saida"] != 0:
        print(
            "AVISO: validação encontrou pendências (status geral: "
            f"{relatorio['status_geral']}); use --strict para retornar código não zero.",
            file=sys.stderr,
        )
        sys.exit(0)
    sys.exit(relatorio["codigo_saida"])


if __name__ == "__main__":
    _cli()
