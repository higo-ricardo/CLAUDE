import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import source_validator as sv  # noqa: E402
from research_log import add_fonte, novo_log, salvar  # noqa: E402


def work(titulo="Um estudo sobre algo", ano=2020, doi="10.1234/abc",
         veiculo="Revista de Testes", retratada=False, notices=None):
    return {
        "title": titulo,
        "year": ano,
        "doi": doi,
        "venue": veiculo,
        "authors": [],
        "is_retracted": retratada,
        "retraction_notices": notices or [],
    }


def resposta(data=None, disponivel=True, erro=None):
    return {"disponivel": disponivel, "data": data or [], "erro": erro}


class FakeClient:
    def __init__(self, nome, doi_data=None, search_data=None, down=False,
                 doi_down=False, search_down=False, erro="offline"):
        self.nome = nome
        self.doi_data = list(doi_data or [])
        self.search_data = list(search_data or [])
        self.down = down
        self.doi_down = doi_down or down
        self.search_down = search_down or down
        self.erro = erro
        self.chamadas = []

    def lookup_doi(self, doi):
        self.chamadas.append(("doi", doi))
        if self.doi_down:
            return resposta(disponivel=False, erro=self.erro)
        return resposta(self.doi_data)

    def search(self, query, limit=5):
        self.chamadas.append(("search", query, limit))
        if self.search_down:
            return resposta(disponivel=False, erro=self.erro)
        return resposta(self.search_data)


def log_com(*fontes):
    log = novo_log("recorte", "ptbr", ["tema"])
    for fonte in fontes:
        base = {
            "autor": "SILVA, João",
            "ano": 2020,
            "titulo": "Um estudo sobre algo",
            "veiculo": "Revista de Testes",
            "tipo": "artigo",
            "url": "",
        }
        base.update(fonte)
        add_fonte(
            log, "tema", base["autor"], base["ano"], base["titulo"],
            base["veiculo"], base["tipo"], base["url"],
            doi=base.get("doi", ""), volume=base.get("volume", ""),
            numero=base.get("numero", ""), paginas=base.get("paginas", ""),
            editora=base.get("editora", ""), local=base.get("local", ""),
            edicao=base.get("edicao", ""), instituicao=base.get("instituicao", ""),
            organizadores=base.get("organizadores", ""),
            acessado_em=base.get("acessado_em", ""),
            data_publicacao=base.get("data_publicacao", ""),
        )
    return log


class FakeFetcher:
    def __init__(self, regras):
        self.regras = regras
        self.chamadas = []

    def __call__(self, url, headers, timeout):
        self.chamadas.append((url, headers, timeout))
        for marcador, valor in self.regras:
            if marcador in url:
                if isinstance(valor, Exception):
                    raise valor
                return valor
        raise AssertionError(f"URL inesperada: {url}")


class TestUtilidades(unittest.TestCase):
    def test_normalizacao_e_similaridade(self):
        self.assertEqual(sv._normalizar_texto("  Atenção: Ação e Inovação! "),
                         "atencao acao e inovacao")
        self.assertEqual(sv._similaridade_titulo("Atenção", "atencao"), 1.0)
        self.assertEqual(sv._similaridade_titulo("", "algo"), 0.0)

    def test_titulos_compativeis_tolera_subtitulo_ausente(self):
        ok, ratio = sv._titulos_compativeis(
            "Um estudo sobre algo: análise empírica",
            "Um estudo sobre algo",
            limiar=0.90,
        )
        self.assertTrue(ok)
        self.assertGreaterEqual(ratio, 0.90)
        self.assertLessEqual(ratio, 1.0)
        ok2, _ = sv._titulos_compativeis(
            "Um estudo sobre algo", "Outro assunto diferente", limiar=0.90
        )
        self.assertFalse(ok2)

    def test_doi_e_ano_helpers(self):
        self.assertEqual(sv._doi_bare("https://doi.org/10.1234/ABC"), "10.1234/abc")
        self.assertEqual(sv._doi_bare("doi: 10.1234/ABC"), "10.1234/abc")
        self.assertEqual(
            sv._doi_da_fonte({"url": "https://doi.org/10.1234/XYZ."}),
            "10.1234/xyz",
        )
        self.assertEqual(sv._doi_da_fonte({"doi": "DOI:10.1/abc"}), "10.1/abc")
        self.assertEqual(sv._ano_int("publicado em 2020"), 2020)
        self.assertIsNone(sv._ano_int("sem ano"))


class TestClientes(unittest.TestCase):
    def test_crossref_lookup_doi_e_search_normalizam(self):
        obra = {
            "DOI": "10.1234/abc",
            "title": ["Um estudo sobre algo"],
            "author": [{"given": "João", "family": "Silva"}],
            "published": {"date-parts": [[2020, 5, 1]]},
            "container-title": ["Revista de Testes"],
            "updated-by": [{"type": "retraction", "DOI": "10.9999/ret", "source": "Crossref"}],
        }
        fetcher = FakeFetcher([
            ("/works/10.1234/abc", {"status": "ok", "message": obra}),
            ("query.bibliographic", {"message": {"items": [obra]}}),
        ])
        client = sv.CrossrefClient(fetcher=fetcher, timeout=7)
        env = {"CROSSREF_MAILTO": "teste@example.org"}
        with patch.dict(os.environ, env, clear=True):
            r_doi = client.lookup_doi("10.1234/abc")
            r_busca = client.search("Um estudo sobre algo", limit=3)

        self.assertTrue(r_doi["disponivel"])
        self.assertEqual(len(r_doi["data"]), 1)
        item = r_doi["data"][0]
        self.assertEqual(item["title"], "Um estudo sobre algo")
        self.assertEqual(item["year"], 2020)
        self.assertEqual(item["doi"], "10.1234/abc")
        self.assertEqual(item["venue"], "Revista de Testes")
        self.assertEqual(item["authors"], ["João Silva"])
        self.assertTrue(item["is_retracted"])
        self.assertEqual(item["retraction_notices"][0]["tipo"], "retraction")

        self.assertTrue(r_busca["disponivel"])
        self.assertEqual(len(r_busca["data"]), 1)
        url_doi, headers_doi, timeout_doi = fetcher.chamadas[0]
        self.assertIn("/works/10.1234/abc", url_doi)
        self.assertIn("mailto=teste%40example.org", url_doi)
        self.assertIn("mailto:teste@example.org", headers_doi["User-Agent"])
        self.assertEqual(timeout_doi, 7)
        self.assertIn("query.bibliographic=Um+estudo+sobre+algo", fetcher.chamadas[1][0])
        self.assertIn("rows=3", fetcher.chamadas[1][0])

    def test_crossref_erros_e_404(self):
        url = "https://api.crossref.org/works/10.1/x"
        client_404 = sv.CrossrefClient(
            fetcher=FakeFetcher([("/works/10.1/x",
                                 urllib.error.HTTPError(url, 404, "Not Found", None, None))])
        )
        r = client_404.lookup_doi("10.1/x")
        self.assertTrue(r["disponivel"])
        self.assertEqual(r["data"], [])
        self.assertIsNone(r["erro"])

        client_500 = sv.CrossrefClient(
            fetcher=FakeFetcher([("/works/10.1/x",
                                 urllib.error.HTTPError(url, 500, "Erro", None, None))])
        )
        r = client_500.lookup_doi("10.1/x")
        self.assertFalse(r["disponivel"])
        self.assertEqual(r["erro"], "HTTP 500")

        client_off = sv.CrossrefClient(
            fetcher=FakeFetcher([("api.crossref.org", urllib.error.URLError("sem rede"))])
        )
        self.assertFalse(client_off.lookup_doi("10.1/x")["disponivel"])
        self.assertFalse(client_off.search("título")["disponivel"])

    def test_openalex_lookup_doi_e_search_normalizam(self):
        obra = {
            "id": "https://openalex.org/W1",
            "title": "Um estudo sobre algo",
            "publication_year": 2020,
            "doi": "https://doi.org/10.1234/abc",
            "primary_location": {"source": {"display_name": "Revista de Testes"}},
            "authorships": [{"author": {"display_name": "João Silva"}}],
            "is_retracted": True,
        }
        fetcher = FakeFetcher([
            ("/works/doi:10.1234/abc", obra),
            ("search=", {"results": [obra]}),
        ])
        client = sv.OpenAlexClient(fetcher=fetcher, timeout=6)
        env = {"OPENALEX_MAILTO": "teste@example.org"}
        with patch.dict(os.environ, env, clear=True):
            r_doi = client.lookup_doi("10.1234/abc")
            r_busca = client.search("Um estudo", limit=2)

        self.assertTrue(r_doi["disponivel"])
        item = r_doi["data"][0]
        self.assertEqual(item["title"], "Um estudo sobre algo")
        self.assertEqual(item["year"], 2020)
        self.assertEqual(item["doi"], "10.1234/abc")
        self.assertEqual(item["venue"], "Revista de Testes")
        self.assertEqual(item["authors"], ["João Silva"])
        self.assertTrue(item["is_retracted"])
        self.assertIn("doi:10.1234/abc", fetcher.chamadas[0][0])
        self.assertIn("mailto=teste%40example.org", fetcher.chamadas[0][0])
        self.assertIn("per-page=2", fetcher.chamadas[1][0])

        self.assertTrue(r_busca["disponivel"])
        self.assertEqual(len(r_busca["data"]), 1)

    def test_openalex_404_e_erro(self):
        url = "https://api.openalex.org/works/doi:10.1/x"
        client_404 = sv.OpenAlexClient(
            fetcher=FakeFetcher([("/works/doi:10.1/x",
                                 urllib.error.HTTPError(url, 404, "Not Found", None, None))])
        )
        r = client_404.lookup_doi("10.1/x")
        self.assertTrue(r["disponivel"])
        self.assertEqual(r["data"], [])

        client_off = sv.OpenAlexClient(
            fetcher=FakeFetcher([("api.openalex.org", urllib.error.URLError("sem rede"))])
        )
        self.assertFalse(client_off.lookup_doi("10.1/x")["disponivel"])
        self.assertFalse(client_off.search("título")["disponivel"])

    def test_criar_clientes(self):
        clientes = sv._criar_clientes("crossref, openalex")
        self.assertEqual([c.nome for c in clientes], ["crossref", "openalex"])
        with self.assertRaises(ValueError):
            sv._criar_clientes("")
        with self.assertRaises(ValueError):
            sv._criar_clientes("crossref,scopus")


class TestAuditoria(unittest.TestCase):
    def test_verificada_alta_por_doi_nos_dois_indices(self):
        log = log_com({"doi": "10.1234/abc", "titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", doi_data=[work()]),
            FakeClient("openalex", doi_data=[work()]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0,
                                gerado_em="2026-01-01T00:00:00+00:00")
        self.assertEqual(rel["gerado_em"], "2026-01-01T00:00:00+00:00")
        self.assertTrue(rel["conforme"])
        self.assertEqual(rel["status_geral"], "verificada")
        self.assertEqual(rel["codigo_saida"], 0)
        self.assertEqual(rel["total_fontes"], 1)
        self.assertEqual(rel["resumo"]["verificadas"], 1)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["confianca"], "alta")
        self.assertEqual(item["indices_encontrados"], ["crossref", "openalex"])
        self.assertEqual(item["doi_informado"], "10.1234/abc")
        self.assertEqual(item["doi_confirmado"], "10.1234/abc")
        self.assertEqual(item["detalhes"]["crossref"]["via"], "doi")
        self.assertEqual(item["detalhes"]["crossref"]["similaridade_titulo"], 1.0)
        self.assertEqual(item["avisos"], [])

    def test_verificada_por_busca_de_titulo_sem_doi(self):
        log = log_com({"titulo": "Um estudo sobre algo: análise empírica"})
        clientes = [
            FakeClient("crossref", search_data=[work(titulo="Um estudo sobre algo")]),
            FakeClient("openalex", search_data=[work(titulo="Um estudo sobre algo")]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["confianca"], "alta")
        self.assertEqual(item["detalhes"]["crossref"]["via"], "titulo")
        self.assertEqual(item["doi_confirmado"], "10.1234/abc")
        self.assertTrue(rel["conforme"])
        self.assertEqual(rel["codigo_saida"], 0)

    def test_um_indice_indisponivel_e_outro_encontra(self):
        log = log_com({"titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[work()]),
            FakeClient("openalex", down=True),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["confianca"], "media")
        self.assertEqual(item["indices_encontrados"], ["crossref"])
        self.assertEqual(item["indices_indisponiveis"], ["openalex"])
        self.assertTrue(any("indisponível" in a for a in item["avisos"]))
        self.assertTrue(rel["conforme"])
        self.assertEqual(rel["codigo_saida"], 0)

    def test_encontrada_em_um_indice_disponivel_confianca_media(self):
        log = log_com({"titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[work()]),
            FakeClient("openalex", search_data=[]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["confianca"], "media")
        self.assertEqual(item["indices_encontrados"], ["crossref"])

    def test_doi_valido_sem_titulo_aceita_por_doi(self):
        log = log_com({"titulo": "", "doi": "10.1234/abc"})
        clientes = [
            FakeClient("crossref", doi_data=[work()]),
            FakeClient("openalex", doi_data=[work()]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["doi_confirmado"], "10.1234/abc")
        self.assertEqual(item["detalhes"]["crossref"]["via"], "doi")

    def test_excecao_inesperada_do_cliente_nao_derruba_auditoria(self):
        class ClienteQuebrado:
            nome = "quebrado"

            def lookup_doi(self, doi):
                raise RuntimeError("falha inesperada")

            def search(self, query, limit=5):
                raise RuntimeError("falha inesperada")

        log = log_com({"titulo": "Um estudo sobre algo", "doi": "10.1234/abc"})
        rel = sv.auditar_fontes(
            log, clientes=[ClienteQuebrado(), FakeClient("crossref", doi_data=[])], sleep=0
        )
        self.assertEqual(rel["fontes"][0]["status"], "nao_verificada")
        self.assertEqual(
            rel["fontes"][0]["detalhes"]["quebrado"]["erro"], "falha inesperada"
        )

    def test_nao_encontrada_nos_dois_indices_disponiveis(self):
        log = log_com({"titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[]),
            FakeClient("openalex", search_data=[]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "nao_encontrada")
        self.assertEqual(item["confianca"], "baixa")
        self.assertFalse(rel["conforme"])
        self.assertEqual(rel["status_geral"], "problemas")
        self.assertEqual(rel["codigo_saida"], 1)
        self.assertEqual(rel["resumo"]["nao_encontradas"], 1)

    def test_conflito_quando_doi_resolve_para_outro_titulo(self):
        log = log_com({"doi": "10.1234/abc", "titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", doi_data=[work(titulo="Outro artigo totalmente diferente")]),
            FakeClient("openalex", doi_data=[work()]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "conflito")
        self.assertEqual(item["confianca"], "baixa")
        self.assertEqual(rel["status_geral"], "problemas")
        self.assertEqual(rel["codigo_saida"], 1)
        self.assertTrue(any("resolveu" in a for a in item["avisos"]))

    def test_conflito_quando_nenhum_indice_confirma_doi_informado(self):
        log = log_com({"doi": "10.1234/abc", "titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[work(doi="10.1234/outro")]),
            FakeClient("openalex", search_data=[]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "conflito")
        self.assertTrue(any("DOI divergente" in a for a in item["avisos"]))
        self.assertTrue(any("nenhum índice confirmou" in a for a in item["avisos"]))

    def test_doi_confirmado_em_um_indice_e_outro_doi_em_outro_e_apenas_aviso(self):
        # Caso real: DOI arXiv confirmado no OpenAlex; busca por título no
        # Crossref encontra a versão SSRN/outro preprint com DOI diferente.
        log = log_com({"doi": "10.1234/abc", "titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[work(doi="10.1234/preprint", ano=2024)]),
            FakeClient("openalex", doi_data=[work(doi="10.1234/abc", ano=2020)]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["confianca"], "alta")
        self.assertEqual(item["doi_confirmado"], "10.1234/abc")
        self.assertTrue(any("Outro DOI encontrado" in a for a in item["avisos"]))
        self.assertFalse(any("DOI divergente" in a for a in item["avisos"]))
        self.assertFalse(any("Ano divergente" in a for a in item["avisos"]))
        self.assertEqual(item["detalhes"]["crossref"]["via"], "titulo")
        self.assertEqual(item["detalhes"]["openalex"]["via"], "doi")
        self.assertTrue(rel["conforme"])
        self.assertEqual(rel["codigo_saida"], 0)

    def test_retratada(self):
        log = log_com({"doi": "10.1234/abc"})
        clientes = [
            FakeClient("crossref", doi_data=[work(retratada=True)]),
            FakeClient("openalex", doi_data=[work()]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "retratada")
        self.assertEqual(item["confianca"], "baixa")
        self.assertEqual(rel["status_geral"], "problemas")
        self.assertEqual(rel["codigo_saida"], 1)
        self.assertTrue(any("retratada" in a for a in item["avisos"]))

    def test_todos_indices_indisponiveis_nao_acusa_fabricacao(self):
        log = log_com({"doi": "10.1234/abc"})
        clientes = [
            FakeClient("crossref", down=True),
            FakeClient("openalex", down=True),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "nao_verificada")
        self.assertEqual(item["confianca"], "indeterminada")
        self.assertFalse(rel["conforme"])
        self.assertEqual(rel["status_geral"], "incompleta")
        self.assertEqual(rel["codigo_saida"], 2)
        self.assertEqual(rel["resumo"]["nao_verificadas"], 1)

    def test_sem_resultado_com_outro_indice_indisponivel_fica_nao_verificada(self):
        log = log_com({"titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[]),
            FakeClient("openalex", down=True),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "nao_verificada")
        self.assertEqual(rel["status_geral"], "incompleta")
        self.assertEqual(rel["codigo_saida"], 2)
        self.assertTrue(any("repita" in a for a in item["avisos"]))

    def test_divergencia_de_ano_gera_aviso_e_confianca_media(self):
        log = log_com({"ano": 2020, "titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[work(ano=2017)]),
            FakeClient("openalex", search_data=[work(ano=2017)]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["confianca"], "media")
        self.assertTrue(any("Ano divergente" in a for a in item["avisos"]))
        self.assertTrue(rel["conforme"])
        self.assertEqual(rel["codigo_saida"], 0)

    def test_tolerancia_de_ano(self):
        log = log_com({"ano": 2020, "titulo": "Um estudo sobre algo"})
        clientes = [
            FakeClient("crossref", search_data=[work(ano=2021)]),
            FakeClient("openalex", search_data=[work(ano=2021)]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0, tolerancia_ano=1)
        item = rel["fontes"][0]
        self.assertEqual(item["status"], "verificada")
        self.assertEqual(item["confianca"], "alta")
        self.assertEqual(item["avisos"], [])

        rel2 = sv.auditar_fontes(log, clientes=clientes, sleep=0, tolerancia_ano=0)
        self.assertEqual(rel2["fontes"][0]["confianca"], "media")
        self.assertTrue(any("Ano divergente" in a for a in rel2["fontes"][0]["avisos"]))

    def test_busca_com_titulo_parecido_mas_abaixo_do_limiar(self):
        log = log_com({"titulo": "Um estudo sobre algo"})
        titulo_aproximado = "Um estudo sobre outra coisa"
        clientes = [
            FakeClient("crossref", search_data=[work(titulo=titulo_aproximado)]),
            FakeClient("openalex", search_data=[work(titulo=titulo_aproximado)]),
        ]
        rel = sv.auditar_fontes(log, clientes=clientes, sleep=0, limiar_titulo=0.90)
        self.assertEqual(rel["fontes"][0]["status"], "nao_encontrada")
        self.assertGreater(rel["fontes"][0]["detalhes"]["crossref"]["similaridade_titulo"], 0.60)
        self.assertLess(rel["fontes"][0]["detalhes"]["crossref"]["similaridade_titulo"], 0.90)

        clientes_baixos = [
            FakeClient("crossref", search_data=[work(titulo=titulo_aproximado)]),
            FakeClient("openalex", search_data=[work(titulo=titulo_aproximado)]),
        ]
        rel2 = sv.auditar_fontes(log, clientes=clientes_baixos, sleep=0, limiar_titulo=0.60)
        self.assertEqual(rel2["fontes"][0]["status"], "verificada")

    def test_log_vazio(self):
        log = novo_log("recorte", "ptbr", ["tema"])
        rel = sv.auditar_fontes(log, clientes=[FakeClient("crossref")], sleep=0)
        self.assertEqual(rel["total_fontes"], 0)
        self.assertFalse(rel["conforme"])
        self.assertEqual(rel["status_geral"], "sem_fontes")
        self.assertEqual(rel["codigo_saida"], 2)
        texto = sv._texto_relatorio(rel)
        self.assertIn("NÃO VERIFICADO", texto)

    def test_usa_clientes_padrao_com_fetcher_injetado(self):
        log = log_com({"titulo": "Um estudo sobre algo"})
        obra_crossref = {
            "DOI": "10.1234/abc",
            "title": ["Um estudo sobre algo"],
            "published": {"date-parts": [[2020]]},
            "container-title": ["Revista"],
        }
        obra_openalex = {
            "id": "https://openalex.org/W1",
            "title": "Um estudo sobre algo",
            "publication_year": 2020,
            "doi": "https://doi.org/10.1234/abc",
            "primary_location": {"source": {"display_name": "Revista"}},
        }
        fetcher = FakeFetcher([
            ("query.bibliographic", {"message": {"items": [obra_crossref]}}),
            ("api.openalex.org", {"results": [obra_openalex]}),
        ])
        rel = sv.auditar_fontes(log, fetcher=fetcher, sleep=0)
        self.assertTrue(rel["conforme"])
        self.assertEqual(rel["indices"], ["crossref", "openalex"])
        item = rel["fontes"][0]
        self.assertEqual(item["indices_encontrados"], ["crossref", "openalex"])
        self.assertEqual(item["confianca"], "alta")

    def test_falha_de_rede_nos_clientes_padrao(self):
        log = log_com({"titulo": "Um estudo sobre algo"})
        fetcher = FakeFetcher([
            ("api.crossref.org", urllib.error.URLError("sem rede")),
            ("api.openalex.org", urllib.error.URLError("sem rede")),
        ])
        rel = sv.auditar_fontes(log, fetcher=fetcher, sleep=0)
        self.assertEqual(rel["fontes"][0]["status"], "nao_verificada")
        self.assertEqual(rel["codigo_saida"], 2)


class TestLogECli(unittest.TestCase):
    def test_anexar_validacao_ao_log_em_ordem(self):
        log = novo_log("recorte", "ptbr", ["tema1", "tema2"])
        add_fonte(log, "tema1", "SILVA, A.", 2020, "T1", "R1", "artigo",
                  doi="10.1/a")
        add_fonte(log, "tema1", "SILVA, B.", 2021, "T2", "R2", "artigo")
        add_fonte(log, "tema2", "SILVA, C.", 2022, "T3", "R3", "artigo")
        rel = sv.auditar_fontes(log, clientes=[FakeClient("crossref", down=True)], sleep=0)
        sv.anexar_validacao_ao_log(log, rel)
        fontes1 = log["subtemas"]["tema1"]["fontes_validadas"]
        fontes2 = log["subtemas"]["tema2"]["fontes_validadas"]
        self.assertEqual(fontes1[0]["validacao_externa"]["status"], "nao_verificada")
        self.assertEqual(fontes1[1]["validacao_externa"]["status"], "nao_verificada")
        self.assertEqual(fontes2[0]["validacao_externa"]["status"], "nao_verificada")
        self.assertEqual(rel["fontes"][2]["titulo"], "T3")

    def _executar_cli(self, argv):
        with patch.object(sys, "argv", ["source_validator.py"] + argv):
            saida = io.StringIO()
            erro = io.StringIO()
            with redirect_stdout(saida), redirect_stderr(erro):
                with self.assertRaises(SystemExit) as ctx:
                    sv._cli()
            return ctx.exception.code, saida.getvalue(), erro.getvalue()

    def test_cli_json_e_atualizar_log(self):
        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "research_log.json"
            log = log_com({"doi": "10.1234/abc", "titulo": "Um estudo sobre algo"})
            salvar(log_path, log)
            clientes = [
                FakeClient("crossref", doi_data=[work()]),
                FakeClient("openalex", doi_data=[work()]),
            ]
            with patch.object(sv, "_criar_clientes", return_value=clientes):
                code, out, err = self._executar_cli([
                    "--log", str(log_path), "--json", "--atualizar-log", "--sleep", "0"
                ])
            self.assertEqual(code, 0)
            rel = json.loads(out)
            self.assertTrue(rel["conforme"])
            self.assertIn("Log atualizado", err)
            atualizado = json.loads(log_path.read_text(encoding="utf-8"))
            val = atualizado["subtemas"]["tema"]["fontes_validadas"][0]["validacao_externa"]
            self.assertEqual(val["status"], "verificada")
            self.assertEqual(val["confianca"], "alta")
            self.assertEqual(val["doi_confirmado"], "10.1234/abc")

    def test_cli_texto_out_e_codigo_1(self):
        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "research_log.json"
            out_path = Path(td) / "relatorio.txt"
            salvar(log_path, log_com({"titulo": "Um estudo sobre algo"}))
            clientes = [FakeClient("crossref", search_data=[])]
            with patch.object(sv, "_criar_clientes", return_value=clientes):
                code, out, err = self._executar_cli([
                    "--log", str(log_path), "--out", str(out_path), "--sleep", "0",
                    "--strict",
                ])
            self.assertEqual(code, 1)
            self.assertEqual(out, "")
            self.assertIn("Relatório de validação gravado", err)
            texto = out_path.read_text(encoding="utf-8")
            self.assertIn("NAO ENCONTRADA", texto)
            self.assertIn("RESULTADO: NÃO CONFORME", texto)

            clientes2 = [FakeClient("crossref", search_data=[])]
            with patch.object(sv, "_criar_clientes", return_value=clientes2):
                code2, out2, err2 = self._executar_cli([
                    "--log", str(log_path), "--json", "--sleep", "0"
                ])
            self.assertEqual(code2, 0)
            self.assertFalse(json.loads(out2)["conforme"])
            self.assertIn("AVISO:", err2)

    def test_cli_codigo_2_sem_rede_e_indices_invalidos(self):
        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "research_log.json"
            salvar(log_path, log_com({"titulo": "Um estudo sobre algo"}))
            clientes = [FakeClient("crossref", down=True), FakeClient("openalex", down=True)]
            with patch.object(sv, "_criar_clientes", return_value=clientes):
                code, out, err = self._executar_cli([
                    "--log", str(log_path), "--json", "--sleep", "0", "--strict"
                ])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(out)["status_geral"], "incompleta")

            code2, out2, err2 = self._executar_cli([
                "--log", str(log_path), "--indices", "crossref,scopus"
            ])
            self.assertEqual(code2, 2)
            self.assertIn("ERRO:", err2)
            self.assertEqual(out2, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
