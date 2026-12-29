import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from reference_formatter import formatar_fonte, gerar_lista_referencias  # noqa: E402
from research_log import add_fonte, novo_log, salvar  # noqa: E402


def fonte(**kwargs):
    base = {
        "autor": "SILVA, João",
        "ano": "2020",
        "titulo": "Título de teste",
        "veiculo": "Revista de Testes",
        "tipo": "artigo",
        "url": "",
    }
    base.update(kwargs)
    return base


def artigo_completo():
    return fonte(
        autor="SILVA, João Carlos; SANTOS, Ana; OLIVEIRA, Maria",
        ano="2020",
        titulo="Um estudo sobre algo",
        veiculo="Revista Brasileira de Testes",
        volume="12",
        numero="3",
        paginas="45-67",
        doi="10.1234/rbt.2020.123",
        url="https://example.org/artigo",
        acessado_em="2026-12-28",
    )


class TestReferenciaAbnt(unittest.TestCase):
    def test_artigo_abnt_completo(self):
        ref = formatar_fonte(artigo_completo(), "abnt")
        self.assertEqual(
            ref,
            "SILVA, João Carlos; SANTOS, Ana; OLIVEIRA, Maria. "
            "Um estudo sobre algo. Revista Brasileira de Testes, v. 12, n. 3, "
            "p. 45-67, 2020. DOI: 10.1234/rbt.2020.123. "
            "Disponível em: https://example.org/artigo. Acesso em: 28 dez. 2026.",
        )
        self.assertNotIn("DATA DE ACESSO A PREENCHER", ref)

    def test_artigo_quatro_autores_et_al_sem_ponto_duplo(self):
        f = fonte(
            autor="SILVA, João; SANTOS, Ana; OLIVEIRA, Maria; PEREIRA, Pedro",
            titulo="Livro de teste",
        )
        ref = formatar_fonte(f, "abnt")
        self.assertIn("SILVA, João et al. Livro de teste.", ref)
        self.assertNotIn("et al..", ref)
        self.assertNotIn("PEREIRA", ref)

    def test_artigo_tres_autores_ficam_todos(self):
        f = fonte(autor="SILVA, João; SANTOS, Ana; OLIVEIRA, Maria")
        ref = formatar_fonte(f, "abnt")
        self.assertIn("SILVA, João; SANTOS, Ana; OLIVEIRA, Maria.", ref)

    def test_sem_url_nao_gera_data_nem_placeholder(self):
        f = fonte(url="", acessado_em="2026-12-28")
        ref = formatar_fonte(f, "abnt")
        self.assertNotIn("Acesso em", ref)
        self.assertNotIn("Disponível em", ref)
        self.assertNotIn("DATA DE ACESSO A PREENCHER", ref)

    def test_url_sem_data_de_acesso_nao_inventa_data(self):
        f = fonte(url="https://example.org/artigo")
        ref = formatar_fonte(f, "abnt")
        self.assertIn("Disponível em: https://example.org/artigo.", ref)
        self.assertNotIn("Acesso em", ref)
        self.assertNotIn("DATA DE ACESSO", ref)

    def test_data_acesso_iso_injetada(self):
        f = fonte(url="https://example.org/artigo")
        ref = formatar_fonte(f, "abnt", data_acesso="2026-12-28")
        self.assertIn("Acesso em: 28 dez. 2026.", ref)

    def test_doi_em_url_nao_duplica_disponivel_em(self):
        f = fonte(url="https://doi.org/10.1234/ABC")
        ref = formatar_fonte(f, "abnt")
        self.assertIn("DOI: 10.1234/abc.", ref)
        self.assertNotIn("Disponível em", ref)

    def test_livro_abnt_com_edicao_local_editora(self):
        f = fonte(
            tipo="livro",
            titulo="Livro de teste",
            veiculo="Editora Exemplo",
            edicao="2",
            local="São Paulo",
            editora="Editora Exemplo",
            ano="2021",
            url="",
        )
        ref = formatar_fonte(f, "abnt")
        self.assertEqual(
            ref,
            "SILVA, João. Livro de teste. 2. ed. São Paulo: Editora Exemplo, 2021.",
        )

    def test_livro_abnt_usa_veiculo_como_editora_fallback(self):
        f = fonte(tipo="livro", titulo="Livro", veiculo="Editora Fallback", ano="2019")
        ref = formatar_fonte(f, "abnt")
        self.assertIn("Editora Fallback, 2019.", ref)

    def test_capitulo_abnt_com_organizadores_e_paginas(self):
        f = fonte(
            tipo="capitulo",
            titulo="Capítulo de teste",
            veiculo="Livro organizado",
            organizadores="SANTOS, Ana; PEREIRA, Pedro",
            paginas="10-25",
            editora="Editora X",
            local="Rio de Janeiro",
            edicao="3",
            ano="2018",
        )
        ref = formatar_fonte(f, "abnt")
        self.assertEqual(
            ref,
            "SILVA, João. Capítulo de teste. In: SANTOS, Ana; PEREIRA, Pedro (org.). "
            "Livro organizado. 3. ed. Rio de Janeiro: Editora X, 2018. p. 10-25.",
        )

    def test_tese_abnt_com_instituicao_e_local(self):
        f = fonte(
            tipo="tese",
            titulo="Tese de teste",
            veiculo="Universidade de São Paulo",
            instituicao="Universidade de São Paulo",
            local="São Paulo",
            ano="2019",
        )
        ref = formatar_fonte(f, "abnt")
        self.assertEqual(
            ref,
            "SILVA, João. Tese de teste. 2019. Tese (Doutorado) – "
            "Universidade de São Paulo, São Paulo.",
        )

    def test_dissertacao_abnt_usa_mestrado_e_grau_customizado(self):
        f = fonte(
            tipo="dissertacao",
            titulo="Dissertação de teste",
            veiculo="Universidade X",
            grau="Mestrado em Educação",
            ano="2021",
        )
        ref = formatar_fonte(f, "abnt")
        self.assertIn("Dissertação (Mestrado em Educação) – Universidade X.", ref)


class TestReferenciaApa(unittest.TestCase):
    def test_artigo_apa_com_tres_autores_e_doi(self):
        ref = formatar_fonte(artigo_completo(), "apa")
        self.assertEqual(
            ref,
            "Silva, J. C., Santos, A., & Oliveira, M. (2020). Um estudo sobre algo. "
            "Revista Brasileira de Testes, 12(3), 45-67. "
            "https://doi.org/10.1234/rbt.2020.123.",
        )

    def test_artigo_apa_dois_autores(self):
        f = fonte(autor="SILVA, João Carlos; SANTOS, Ana", url="")
        ref = formatar_fonte(f, "apa")
        self.assertEqual(
            ref,
            "Silva, J. C., & Santos, A. (2020). Título de teste. Revista de Testes.",
        )

    def test_apa_vinte_e_um_autores_usa_reticencias(self):
        autores = [f"AUTOR{i:02d}, Nome" for i in range(1, 22)]
        f = fonte(autor="; ".join(autores), url="")
        ref = formatar_fonte(f, "apa")
        self.assertIn("Autor19, N., ... Autor21, N.", ref)
        self.assertNotIn("Autor20, N.", ref)

    def test_livro_apa_com_edicao_e_editora(self):
        f = fonte(
            tipo="livro",
            titulo="Livro de teste",
            edicao="2",
            editora="Editora Exemplo",
            local="São Paulo",
            ano="2021",
        )
        ref = formatar_fonte(f, "apa")
        self.assertEqual(
            ref,
            "Silva, J. (2021). Livro de teste (2. ed.). Editora Exemplo.",
        )

    def test_capitulo_apa_com_editores_e_paginas(self):
        f = fonte(
            tipo="capitulo",
            titulo="Capítulo de teste",
            veiculo="Livro organizado",
            organizadores="SANTOS, Ana; PEREIRA, Pedro",
            paginas="10-25",
            editora="Editora X",
            ano="2018",
        )
        ref = formatar_fonte(f, "apa")
        self.assertEqual(
            ref,
            "Silva, J. (2018). Capítulo de teste. In A. Santos & P. Pereira (Eds.), "
            "Livro organizado (pp. 10-25). Editora X.",
        )

    def test_tese_e_dissertacao_apa(self):
        tese = fonte(tipo="tese", titulo="Tese", veiculo="USP", ano="2019", url="")
        dissertacao = fonte(
            tipo="dissertacao", titulo="Dissertação", veiculo="UnB", ano="2021", url=""
        )
        self.assertEqual(
            formatar_fonte(tese, "apa"),
            "Silva, J. (2019). Tese [Doctoral dissertation, USP].",
        )
        self.assertEqual(
            formatar_fonte(dissertacao, "apa"),
            "Silva, J. (2021). Dissertação [Master's thesis, UnB].",
        )


class TestReferenciaVancouver(unittest.TestCase):
    def test_artigo_vancouver_com_doi_e_volume(self):
        ref = formatar_fonte(artigo_completo(), "vancouver")
        self.assertEqual(
            ref,
            "Silva JC, Santos A, Oliveira M. Um estudo sobre algo. "
            "Revista Brasileira de Testes. 2020;12(3):45-67. "
            "doi: 10.1234/rbt.2020.123.",
        )

    def test_artigo_vancouver_sete_autores_et_al(self):
        autores = [f"AUTOR{i}, Nome" for i in range(1, 8)]
        f = fonte(autor="; ".join(autores), url="")
        ref = formatar_fonte(f, "vancouver")
        self.assertIn("Autor1 N, Autor2 N, Autor3 N, Autor4 N, Autor5 N, Autor6 N, et al.", ref)
        self.assertNotIn("Autor7", ref)
        self.assertNotIn("et al..", ref)

    def test_livro_vancouver_com_edicao_local_editora(self):
        f = fonte(
            tipo="livro",
            titulo="Livro de teste",
            edicao="2",
            local="São Paulo",
            editora="Editora Exemplo",
            ano="2021",
        )
        ref = formatar_fonte(f, "vancouver")
        self.assertEqual(
            ref,
            "Silva J. Livro de teste. 2. ed. São Paulo: Editora Exemplo; 2021.",
        )

    def test_capitulo_vancouver(self):
        f = fonte(
            tipo="capitulo",
            titulo="Capítulo de teste",
            veiculo="Livro organizado",
            organizadores="SANTOS, Ana; PEREIRA, Pedro",
            paginas="10-25",
            editora="Editora X",
            local="Rio de Janeiro",
            edicao="3",
            ano="2018",
        )
        ref = formatar_fonte(f, "vancouver")
        self.assertEqual(
            ref,
            "Silva J. Capítulo de teste. In: Santos A, Pereira P, editors. "
            "Livro organizado. 3. ed. Rio de Janeiro: Editora X; 2018. p. 10-25.",
        )

    def test_tese_vancouver(self):
        f = fonte(
            tipo="tese",
            titulo="Tese de teste",
            veiculo="USP",
            local="São Paulo",
            ano="2019",
        )
        ref = formatar_fonte(f, "vancouver")
        self.assertEqual(
            ref,
            "Silva J. Tese de teste [tese]. São Paulo: USP; 2019.",
        )


class TestReferenciaSiteEOutros(unittest.TestCase):
    def test_site_abnt_usa_data_publicacao_e_acesso(self):
        f = fonte(
            tipo="site",
            titulo="Página de teste",
            veiculo="Portal Exemplo",
            ano="2022",
            data_publicacao="2026-12-20",
            url="https://example.org/pagina",
            acessado_em="2026-12-28",
        )
        ref = formatar_fonte(f, "abnt")
        self.assertEqual(
            ref,
            "SILVA, João. Página de teste. Portal Exemplo, 20 dez. 2026. "
            "Disponível em: https://example.org/pagina. Acesso em: 28 dez. 2026.",
        )

    def test_site_apa_e_vancouver(self):
        f = fonte(
            tipo="site",
            titulo="Página de teste",
            veiculo="Portal Exemplo",
            ano="2022",
            url="https://example.org/pagina",
            acessado_em="2026-12-28",
        )
        self.assertEqual(
            formatar_fonte(f, "apa"),
            "Silva, J. (2022). Página de teste. Portal Exemplo. "
            "https://example.org/pagina.",
        )
        self.assertEqual(
            formatar_fonte(f, "vancouver"),
            "Silva J. Página de teste [Internet]. Portal Exemplo; 2022. "
            "Available from: https://example.org/pagina. Acesso em: 28 dez. 2026.",
        )

    def test_aliases_ingleses_e_lista_de_autores(self):
        f = {
            "authors": ["SILVA, João Carlos", "SANTOS, Ana"],
            "year": 2020,
            "title": "English aliases",
            "journal": "Journal of Tests",
            "tipo": "artigo",
            "volume": "9",
            "issue": "2",
            "pages": "10-20",
            "doi": "https://doi.org/10.5555/abc",
        }
        ref = formatar_fonte(f, "apa")
        self.assertIn("Silva, J. C., & Santos, A. (2020). English aliases.", ref)
        self.assertIn("Journal of Tests, 9(2), 10-20.", ref)
        self.assertIn("https://doi.org/10.5555/abc.", ref)

    def test_estilo_invalido(self):
        with self.assertRaises(ValueError):
            formatar_fonte(fonte(), "chicago")

    def test_tipo_desconhecido_cai_em_site(self):
        f = fonte(tipo="relatorio", url="https://example.org/rel", ano="2020")
        ref = formatar_fonte(f, "abnt")
        self.assertIn("Disponível em: https://example.org/rel.", ref)


class TestListaELog(unittest.TestCase):
    def test_gerar_lista_ordena_e_usa_metadados(self):
        log = novo_log("recorte", "ptbr", ["tema"])
        add_fonte(
            log, "tema", "SILVA, João", 2020, "Segundo", "Revista B",
            "artigo", url="https://example.org/b", doi="10.1/b",
            volume="2", numero="1", paginas="1-5",
        )
        add_fonte(
            log, "tema", "ALMEIDA, Ana", 2019, "Primeiro", "Revista A",
            "artigo", url="", volume="1", paginas="10-15",
        )
        refs = gerar_lista_referencias(log, "abnt", data_acesso="2026-12-28")
        self.assertEqual(len(refs), 2)
        self.assertTrue(refs[0].startswith("ALMEIDA, Ana. Primeiro."))
        self.assertIn("v. 1, p. 10-15, 2019.", refs[0])
        self.assertTrue(refs[1].startswith("SILVA, João. Segundo."))
        self.assertIn("DOI: 10.1/b.", refs[1])
        self.assertIn("v. 2, n. 1, p. 1-5, 2020.", refs[1])
        self.assertIn("Acesso em: 28 dez. 2026.", refs[1])

    def test_add_fonte_omite_metadados_vazios_e_armazena_preenchidos(self):
        log = novo_log("recorte", "ptbr", ["tema"])
        add_fonte(
            log, "tema", "SILVA, João", 2020, "Titulo", "Revista", "artigo",
            doi="10.1/x", volume="3", numero="", paginas="1-2",
            editora="", local="", edicao="", instituicao="",
            organizadores="", acessado_em="2026-12-28", data_publicacao="",
        )
        f = log["subtemas"]["tema"]["fontes_validadas"][0]
        self.assertEqual(f["doi"], "10.1/x")
        self.assertEqual(f["volume"], "3")
        self.assertEqual(f["paginas"], "1-2")
        self.assertEqual(f["acessado_em"], "2026-12-28")
        for vazio in ("numero", "editora", "local", "edicao", "instituicao",
                      "organizadores", "data_publicacao"):
            self.assertNotIn(vazio, f)

    def test_gerar_lista_estilo_invalido(self):
        log = novo_log("recorte", "ptbr", ["tema"])
        with self.assertRaises(ValueError):
            gerar_lista_referencias(log, "chicago")

    def test_cli_data_acesso_e_json(self):
        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "research_log.json"
            log = novo_log("recorte", "ptbr", ["tema"])
            add_fonte(
                log, "tema", "SILVA, João", 2022, "Página de teste",
                "Portal Exemplo", "site", url="https://example.org/pagina",
            )
            salvar(log_path, log)
            resultado = subprocess.run(
                [sys.executable, str(SCRIPTS / "reference_formatter.py"),
                 "--log", str(log_path), "--estilo", "abnt", "--json",
                 "--data-acesso", "2026-12-28"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(resultado.returncode, 0, resultado.stderr)
            refs = json.loads(resultado.stdout)
            self.assertEqual(len(refs), 1)
            self.assertIn("Disponível em: https://example.org/pagina.", refs[0])
            self.assertIn("Acesso em: 28 dez. 2026.", refs[0])
            self.assertNotIn("DATA DE ACESSO A PREENCHER", refs[0])

    def test_cli_research_log_add_fonte_com_metadados(self):
        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "research_log.json"
            py = sys.executable
            r1 = subprocess.run(
                [py, str(SCRIPTS / "research_log.py"), "init", "--log", str(log_path),
                 "--recorte", "teste", "--idioma", "ptbr", "--subtemas", "tema"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            r2 = subprocess.run(
                [py, str(SCRIPTS / "research_log.py"), "add-fonte",
                 "--log", str(log_path), "--subtema", "tema",
                 "--autor", "SILVA, João; SANTOS, Ana", "--ano", "2020",
                 "--titulo", "Artigo", "--veiculo", "Revista", "--tipo", "artigo",
                 "--url", "https://example.org/a", "--doi", "10.1/abc",
                 "--volume", "10", "--numero", "2", "--paginas", "1-9",
                 "--acessado-em", "2026-12-28"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            log = json.loads(log_path.read_text(encoding="utf-8"))
            fonte_log = log["subtemas"]["tema"]["fontes_validadas"][0]
            self.assertEqual(fonte_log["volume"], "10")
            self.assertEqual(fonte_log["numero"], "2")
            self.assertEqual(fonte_log["doi"], "10.1/abc")
            self.assertEqual(fonte_log["acessado_em"], "2026-12-28")
            self.assertIn(";", fonte_log["autor"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
