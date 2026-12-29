import base64
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from docx import Document  # noqa: E402
from docx.shared import Cm  # noqa: E402

from docx_builder import montar_documento  # noqa: E402
from research_log import add_fonte, novo_log, salvar  # noqa: E402

PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAE0lEQVR4nGM8ISfHAANM"
    "cBY6BwAm2gEKUjNC5gAAAABJRU5ErkJggg=="
)


def criar_png(caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(base64.b64decode(PNG_BASE64))


def config_base():
    return {
        "meta": {
            "titulo": "Artigo de teste",
            "autores": ["Silva, João (Universidade X)"],
            "resumo": "Resumo do artigo.",
            "palavras_chave": ["teste", "docx"],
            "abstract": "Abstract of the article.",
            "keywords": ["test", "docx"],
            "periodico_alvo": "Revista de Testes",
            "norma_citacao": "abnt",
            "nota_origem": "",
        },
        "secoes": [
            {"titulo": "Introdução", "texto": "Primeiro parágrafo.\n\nSegundo parágrafo."},
            {"titulo": "Método", "texto": "Texto do método."},
            {"titulo": "Resultados", "texto": "Texto dos resultados."},
            {"titulo": "Conclusão", "texto": "Texto da conclusão."},
        ],
        "referencias": ["SILVA, João. Referência de teste. 2020."],
    }


def textos_parametros(doc):
    return [p.text for p in doc.paragraphs]


def indice_texto(textos, procurado):
    for i, texto in enumerate(textos):
        if procurado in texto:
            return i
    raise AssertionError(f"Texto não encontrado: {procurado!r}; textos={textos!r}")


class TestDocxBuilder(unittest.TestCase):
    def test_backward_compatibility_sem_tabelas_figuras(self):
        with tempfile.TemporaryDirectory() as td:
            doc = montar_documento(config_base(), base_dir=td)
            caminho = Path(td) / "artigo.docx"
            doc.save(str(caminho))
            self.assertGreater(caminho.stat().st_size, 0)

            aberto = Document(str(caminho))
            textos = textos_parametros(aberto)
            self.assertIn("Artigo de teste", textos)
            self.assertIn("RESUMO", textos)
            self.assertIn("ABSTRACT", textos)
            self.assertIn("INTRODUÇÃO", textos)
            self.assertIn("CONCLUSÃO", textos)
            self.assertIn("REFERÊNCIAS", textos)
            self.assertIn("SILVA, João. Referência de teste. 2020.", textos)
            self.assertEqual(len(aberto.tables), 0)
            self.assertEqual(len(aberto.inline_shapes), 0)

    def test_tabela_e_figura_ancoradas_em_secoes(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            criar_png(base / "figuras" / "fluxo.png")
            config = config_base()
            config["tabelas"] = [{
                "titulo": "Perfil dos participantes",
                "secao": "Resultados",
                "cabecalhos": ["Variável", "n", "%"],
                "linhas": [["Idade", 50, "100"], ["Sexo", 25]],
                "fonte": "elaborada pelos autores.",
                "notas": "Valores aproximados.",
            }]
            config["figuras"] = [{
                "titulo": "Fluxo metodológico",
                "secao": "Método",
                "caminho": "figuras/fluxo.png",
                "largura_cm": 10,
                "fonte": "Fonte: dados primários.",
            }]

            doc = montar_documento(config, base_dir=base)
            caminho = base / "artigo.docx"
            doc.save(str(caminho))

            aberto = Document(str(caminho))
            textos = textos_parametros(aberto)
            i_metodo = indice_texto(textos, "MÉTODO")
            i_texto_metodo = indice_texto(textos, "Texto do método.")
            i_figura = indice_texto(textos, "Figura 1 – Fluxo metodológico")
            i_resultados = indice_texto(textos, "RESULTADOS")
            i_texto_resultados = indice_texto(textos, "Texto dos resultados.")
            i_tabela = indice_texto(textos, "Tabela 1 – Perfil dos participantes")
            i_conclusao = indice_texto(textos, "CONCLUSÃO")
            i_referencias = indice_texto(textos, "REFERÊNCIAS")

            self.assertLess(i_metodo, i_texto_metodo)
            self.assertLess(i_texto_metodo, i_figura)
            self.assertLess(i_figura, i_resultados)
            self.assertLess(i_resultados, i_texto_resultados)
            self.assertLess(i_texto_resultados, i_tabela)
            self.assertLess(i_tabela, i_conclusao)
            self.assertLess(i_conclusao, i_referencias)

            self.assertIn("Fonte: elaborada pelos autores.", textos)
            self.assertIn("Fonte: dados primários.", textos)
            self.assertIn("Nota: Valores aproximados.", textos)

            self.assertEqual(len(aberto.tables), 1)
            tabela = aberto.tables[0]
            self.assertEqual(tabela.style.name, "Table Grid")
            self.assertEqual(
                [[c.text for c in row.cells] for row in tabela.rows],
                [["Variável", "n", "%"], ["Idade", "50", "100"], ["Sexo", "25", ""]],
            )
            self.assertTrue(tabela.rows[0].cells[0].paragraphs[0].runs[0].bold)
            self.assertEqual(tabela.rows[0].cells[0].paragraphs[0].runs[0].font.name,
                             "Times New Roman")

            self.assertEqual(len(aberto.inline_shapes), 1)
            self.assertAlmostEqual(aberto.inline_shapes[0].width.cm, 10.0, places=1)
            self.assertAlmostEqual(
                aberto.inline_shapes[0].width.cm, Cm(10).cm, places=1
            )
            self.assertEqual(
                aberto.inline_shapes[0]._inline.docPr.get("descr"),
                "Fluxo metodológico",
            )

    def test_sem_ancora_vai_para_fim_do_corpo_antes_das_referencias(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            criar_png(base / "img.png")
            config = config_base()
            config["tabelas"] = [{
                "titulo": "Tabela final",
                "cabecalhos": ["A", "B"],
                "linhas": [["1", "2"]],
            }]
            config["figuras"] = [{
                "titulo": "Figura final",
                "caminho": "img.png",
            }]
            doc = montar_documento(config, base_dir=base)
            textos = textos_parametros(doc)
            i_conclusao = indice_texto(textos, "CONCLUSÃO")
            i_texto_conclusao = indice_texto(textos, "Texto da conclusão.")
            i_tabela = indice_texto(textos, "Tabela 1 – Tabela final")
            i_figura = indice_texto(textos, "Figura 1 – Figura final")
            i_referencias = indice_texto(textos, "REFERÊNCIAS")
            self.assertLess(i_conclusao, i_texto_conclusao)
            self.assertLess(i_texto_conclusao, i_tabela)
            self.assertLess(i_tabela, i_figura)
            self.assertLess(i_figura, i_referencias)

    def test_ordem_id_customizado_e_listas_dentro_da_secao(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            criar_png(base / "img.png")
            config = config_base()
            secao_resultados = config["secoes"][2]
            secao_resultados["tabelas"] = [{
                "id": "Tabela A",
                "titulo": "Tabela da seção",
                "colunas": ["X", "Y"],
                "dados": [["a", "b"]],
                "ordem": 2,
            }]
            secao_resultados["figuras"] = [{
                "id": "Figura A",
                "titulo": "Figura da seção",
                "arquivo": "img.png",
                "largura": 8,
                "ordem": 1,
            }]
            doc = montar_documento(config, base_dir=base)
            textos = textos_parametros(doc)
            i_texto_resultados = indice_texto(textos, "Texto dos resultados.")
            i_figura = indice_texto(textos, "Figura A – Figura da seção")
            i_tabela = indice_texto(textos, "Tabela A – Tabela da seção")
            i_conclusao = indice_texto(textos, "CONCLUSÃO")
            self.assertLess(i_texto_resultados, i_figura)
            self.assertLess(i_figura, i_tabela)
            self.assertLess(i_tabela, i_conclusao)
            self.assertEqual(len(doc.tables), 1)
            self.assertEqual(doc.tables[0].rows[0].cells[0].text, "X")
            self.assertEqual(len(doc.inline_shapes), 1)

    def test_aliases_e_fonte_sem_prefixo(self):
        with tempfile.TemporaryDirectory() as td:
            config = config_base()
            config["tabelas"] = [{
                "titulo": "Aliases",
                "secao": "Introdução",
                "headers": ["H1", "H2"],
                "rows": [["v1", "v2"]],
                "source": "IBGE (2020).",
                "notes": "Nota: dados públicos.",
            }]
            doc = montar_documento(config, base_dir=td)
            textos = textos_parametros(doc)
            self.assertIn("Tabela 1 – Aliases", textos)
            self.assertIn("Fonte: IBGE (2020).", textos)
            self.assertIn("Nota: dados públicos.", textos)

    def test_referencias_log_relativo_ao_config(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            log = novo_log("recorte", "ptbr", ["tema"])
            add_fonte(
                log, "tema", "SILVA, João", 2020, "Artigo de teste",
                "Revista de Testes", "artigo", volume="12", numero="3",
                paginas="45-67", doi="10.1234/abc",
            )
            salvar(base / "research_log.json", log)
            config = config_base()
            del config["referencias"]
            config["referencias_log"] = "research_log.json"
            doc = montar_documento(config, base_dir=base)
            textos = textos_parametros(doc)
            self.assertIn("REFERÊNCIAS", textos)
            self.assertTrue(any(
                "SILVA, João. Artigo de teste. Revista de Testes, v. 12, n. 3, p. 45-67, 2020."
                in texto for texto in textos
            ))

    def test_erros_de_configuracao(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            criar_png(base / "img.png")
            config = config_base()
            config["tabelas"] = [{
                "titulo": "Sem cabecalhos", "secao": "Resultados", "linhas": [["a"]]
            }]
            with self.assertRaises(ValueError):
                montar_documento(config, base_dir=base)

            config = config_base()
            config["tabelas"] = [{
                "titulo": "Linha grande", "cabecalhos": ["A"],
                "linhas": [["a", "b"]],
            }]
            with self.assertRaises(ValueError):
                montar_documento(config, base_dir=base)

            config = config_base()
            config["tabelas"] = [{
                "titulo": "Ancora ruim", "secao": "Inexistente",
                "cabecalhos": ["A"], "linhas": [["a"]],
            }]
            with self.assertRaises(ValueError):
                montar_documento(config, base_dir=base)

            config = config_base()
            config["figuras"] = [{
                "titulo": "Ausente", "secao": "Método", "caminho": "nao_existe.png"
            }]
            with self.assertRaises(FileNotFoundError):
                montar_documento(config, base_dir=base)

            config = config_base()
            config["figuras"] = [{"titulo": "Sem caminho", "secao": "Método"}]
            with self.assertRaises(ValueError):
                montar_documento(config, base_dir=base)

            config = config_base()
            config["figuras"] = [{
                "titulo": "URL remota", "caminho": "https://example.org/img.png"
            }]
            with self.assertRaises(ValueError):
                montar_documento(config, base_dir=base)

            config = config_base()
            config["figuras"] = [{
                "titulo": "Largura negativa", "caminho": "img.png", "largura_cm": -1
            }]
            with self.assertRaises(ValueError):
                montar_documento(config, base_dir=base)

            config = config_base()
            config["tabelas"] = [{
                "titulo": "Larguras erradas", "cabecalhos": ["A", "B"],
                "linhas": [["1", "2"]], "larguras_cm": [2],
            }]
            with self.assertRaises(ValueError):
                montar_documento(config, base_dir=base)

    def test_meta_ausente_nao_gera_placeholders_a_preencher(self):
        with tempfile.TemporaryDirectory() as td:
            config = {"meta": {}, "secoes": [], "referencias": []}
            doc = montar_documento(config, base_dir=td)
            todo_texto = "\n".join(p.text for p in doc.paragraphs)
            self.assertNotIn("A PREENCHER", todo_texto)
            self.assertNotIn("DATA DE ACESSO", todo_texto)
            caminho = Path(td) / "sem_meta.docx"
            doc.save(str(caminho))
            self.assertGreater(caminho.stat().st_size, 0)

    def test_cli_gera_docx_com_imagem_relativa(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            criar_png(base / "figuras" / "fluxo.png")
            config = config_base()
            config["figuras"] = [{
                "titulo": "Fluxo via CLI",
                "secao": "Método",
                "caminho": "figuras/fluxo.png",
                "largura_cm": 6,
            }]
            config_path = base / "artigo.json"
            out_path = base / "artigo.docx"
            config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            resultado = subprocess.run(
                [sys.executable, str(SCRIPTS / "docx_builder.py"),
                 "--config", str(config_path), "--out", str(out_path)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=td,
            )
            self.assertEqual(resultado.returncode, 0, resultado.stderr)
            self.assertIn("Documento gerado em", resultado.stdout)
            self.assertTrue(out_path.exists())
            aberto = Document(str(out_path))
            self.assertEqual(len(aberto.tables), 0)
            self.assertEqual(len(aberto.inline_shapes), 1)
            self.assertIn("Figura 1 – Fluxo via CLI", textos_parametros(aberto))


if __name__ == "__main__":
    unittest.main(verbosity=2)
