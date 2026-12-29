"""Testes do citation_checker.py (biblioteca padrão: unittest)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SCRIPTS = RAIZ / "scripts"
sys.path.insert(0, str(SCRIPTS))

import citation_checker as cc  # noqa: E402


def fonte(autor, ano, titulo="Título de teste"):
    return {
        "autor": autor,
        "ano": ano,
        "titulo": titulo,
        "veiculo": "Revista de Teste",
        "tipo": "artigo",
        "url": "https://exemplo.org/fonte",
        "lido": True,
    }


def log_com(*fontes):
    return {
        "recorte": "teste",
        "idioma": "ptbr",
        "subtemas": {
            "geral": {
                "buscas_ptbr": ["busca de teste"],
                "buscas_en": [],
                "fontes_validadas": list(fontes),
            }
        },
    }


def rodar_cli(rascunho, log, *extras):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        draft_path = tmp / "rascunho.md"
        log_path = tmp / "research_log.json"
        draft_path.write_text(rascunho, encoding="utf-8")
        log_path.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "citation_checker.py"),
                "--draft", str(draft_path),
                "--log", str(log_path),
                *extras,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )


class TestExtracaoParentetica(unittest.TestCase):
    def test_aceita_minuscula_e_maiuscula(self):
        texto = "Estudos mostram (Silva, 2020) e também (SILVA, 2020)."
        self.assertEqual(
            cc.extrair_citacoes(texto),
            [("SILVA", "2020"), ("SILVA", "2020")],
        )

    def test_multiplos_autores_formatos(self):
        texto = (
            "(SILVA; SANTOS, 2020); (Silva & Santos, 2021); "
            "(Silva, Santos e Oliveira, 2022); (SILVA et al., 2023)."
        )
        refs = cc.extrair_referencias_citadas(texto)
        self.assertEqual(
            [r["autores"] for r in refs],
            [
                ["SILVA", "SANTOS"],
                ["SILVA", "SANTOS"],
                ["SILVA", "SANTOS", "OLIVEIRA"],
                ["SILVA"],
            ],
        )
        self.assertEqual([r["ano"] for r in refs], ["2020", "2021", "2022", "2023"])

    def test_multiplas_obras_no_mesmo_parenteses(self):
        texto = "(Silva, 2020; Santos, 2021; OLIVEIRA; PEREIRA, 2022)"
        refs = cc.extrair_referencias_citadas(texto)
        self.assertEqual(
            [(r["autores"], r["ano"]) for r in refs],
            [
                (["SILVA"], "2020"),
                (["SANTOS"], "2021"),
                (["OLIVEIRA", "PEREIRA"], "2022"),
            ],
        )

    def test_localizador_de_pagina(self):
        texto = "(Silva, 2020, p. 12-15); (SANTOS, 2021, pág. 4)"
        refs = cc.extrair_referencias_citadas(texto)
        self.assertEqual(
            [(r["autores"], r["ano"]) for r in refs],
            [(["SILVA"], "2020"), (["SANTOS"], "2021")],
        )

    def test_particula_e_apostrofo_no_sobrenome(self):
        texto = "(VAN DER BERG, 2020); (D'ÁVILA, 2021)"
        refs = cc.extrair_referencias_citadas(texto)
        self.assertEqual(
            [r["autores"] for r in refs],
            [["VAN DER BERG"], ["D'ÁVILA"]],
        )


class TestExtracaoNarrativa(unittest.TestCase):
    def test_narrativas_minuscula_maiuscula_multiplos_et_al(self):
        texto = (
            "Silva (2020) afirma. SILVA (2021) também. "
            "Silva e Santos (2022) dizem. Silva et al. (2023) mostram."
        )
        refs = cc.extrair_referencias_citadas(texto)
        self.assertEqual(
            [r["autores"] for r in refs],
            [
                ["SILVA"],
                ["SILVA"],
                ["SILVA", "SANTOS"],
                ["SILVA"],
            ],
        )
        self.assertEqual([r["ano"] for r in refs], ["2020", "2021", "2022", "2023"])
        self.assertTrue(all(r["tipo"] == "narrativa" for r in refs))

    def test_narrativa_com_cue_e_localizador(self):
        texto = "Segundo Oliveira (2024, p. 7), o dado procede."
        refs = cc.extrair_referencias_citadas(texto)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["autores"], ["OLIVEIRA"])
        self.assertEqual(refs[0]["ano"], "2024")

    def test_narrativa_com_tres_autores_e_et_al_maiusculo(self):
        texto = "Silva, Santos e Oliveira (2020) e SILVA ET AL. (2021) mostram."
        refs = cc.extrair_referencias_citadas(texto)
        self.assertEqual(
            [r["autores"] for r in refs],
            [["SILVA", "SANTOS", "OLIVEIRA"], ["SILVA"]],
        )
        self.assertEqual([r["ano"] for r in refs], ["2020", "2021"])

    def test_nao_confunde_ano_solto_com_citacao(self):
        texto = "Tabela 1 (2020). O ano de 2021 (2021) foi atípico."
        self.assertEqual(cc.extrair_citacoes(texto), [])


class TestAuditoria(unittest.TestCase):
    def test_multiplos_autores_aceitos_com_log_so_do_primeiro(self):
        log = log_com(fonte("SILVA, João", 2020))
        r = cc.auditar_citacoes("(SILVA; SANTOS, 2020)", log)
        self.assertEqual(r["total_citacoes_no_texto"], 1)
        self.assertEqual(len(r["citacoes_ok"]), 1)
        self.assertEqual(r["citacoes_orfas"], [])
        self.assertEqual(r["citacoes_ok"][0]["autores"], ["SILVA", "SANTOS"])
        self.assertEqual([u["autor"] for u in r["autores_nao_confirmados"]], ["SANTOS"])
        self.assertTrue(r["conforme"])
        self.assertTrue(any("coautor" in a for a in r["avisos"]))

    def test_multiplos_autores_no_log_sem_aviso_de_coautor(self):
        log = log_com(fonte("SILVA, João; SANTOS, Ana", 2020))
        r = cc.auditar_citacoes("(SILVA; SANTOS, 2020)", log)
        self.assertTrue(r["conforme"])
        self.assertEqual(r["autores_nao_confirmados"], [])
        self.assertEqual(r["fontes_validadas_nao_citadas"], [])

    def test_narrativa_verificada(self):
        log = log_com(
            fonte("SILVA, João", 2020),
            fonte("SILVA, João", 2021),
            fonte("SANTOS, Ana", 2022),
            fonte("SILVA, João", 2023),
        )
        texto = (
            "Silva (2020) afirma. SILVA (2021) também. "
            "Silva e Santos (2022) dizem. Silva et al. (2023) mostram."
        )
        r = cc.auditar_citacoes(texto, log)
        self.assertEqual(r["total_citacoes_no_texto"], 4)
        self.assertEqual(r["citacoes_orfas"], [])
        self.assertTrue(r["conforme"])
        self.assertEqual(r["status"], "OK")

    def test_citacao_orfa_exit_1(self):
        log = log_com(fonte("SILVA, João", 2020))
        r = cc.auditar_citacoes("(FULANO, 2099)", log)
        self.assertEqual(r["total_citacoes_no_texto"], 1)
        self.assertEqual(len(r["citacoes_orfas"]), 1)
        self.assertFalse(r["conforme"])
        self.assertEqual(r["status"], "CITACOES_ORFAS")

        res = rodar_cli("(FULANO, 2099)", log)
        self.assertEqual(res.returncode, 1)
        self.assertIn("NÃO redigir", res.stdout)
        self.assertIn("FULANO", res.stdout)

    def test_fontes_nao_citadas(self):
        log = log_com(
            fonte("SILVA, João", 2020),
            fonte("SANTOS, Ana", 2021, "Outro título"),
        )
        r = cc.auditar_citacoes("(Silva, 2020)", log)
        self.assertTrue(r["conforme"])
        self.assertEqual(len(r["fontes_validadas_nao_citadas"]), 1)
        self.assertEqual(r["fontes_validadas_nao_citadas"][0]["autor"], "SANTOS, Ana")

    def test_parenteses_e_narrativa_na_mesma_frase(self):
        log = log_com(fonte("SILVA, João", 2020))
        r = cc.auditar_citacoes("Segundo Silva (2020), o resultado confirma (SILVA, 2020).", log)
        self.assertEqual(r["total_citacoes_no_texto"], 2)
        self.assertEqual(r["citacoes_orfas"], [])
        self.assertTrue(r["conforme"])


class TestSemCitacoesENumericas(unittest.TestCase):
    def test_zero_citacoes_nunca_e_ok(self):
        log = log_com(fonte("SILVA, João", 2020))
        r = cc.auditar_citacoes("Rascunho ainda sem citações.", log)
        self.assertEqual(r["total_citacoes_no_texto"], 0)
        self.assertFalse(r["conforme"])
        self.assertEqual(r["status"], "SEM_CITACOES_AUTOR_DATA")
        self.assertTrue(any("Nenhuma citação autor-data" in a for a in r["avisos"]))

        res = rodar_cli("Rascunho ainda sem citações.", log)
        self.assertEqual(res.returncode, 2)
        self.assertIn("AVISO", res.stdout)
        self.assertIn("NÃO VERIFICADO", res.stdout)
        self.assertNotIn("RESULTADO: OK", res.stdout)

        res_json = rodar_cli("Rascunho ainda sem citações.", log, "--json")
        self.assertEqual(res_json.returncode, 2)
        data = json.loads(res_json.stdout)
        self.assertFalse(data["conforme"])
        self.assertEqual(data["status"], "SEM_CITACOES_AUTOR_DATA")

    def test_vancouver_numerico_detectado_e_declarado_nao_suportado(self):
        log = log_com(fonte("SILVA, João", 2020))
        texto = "Estudos anteriores [1] e revisões [2-4] sustentam o argumento."
        r = cc.auditar_citacoes(texto, log)
        self.assertEqual(r["total_citacoes_no_texto"], 0)
        self.assertEqual(r["total_citacoes_numericas_detectadas"], 2)
        self.assertEqual(r["citacoes_numericas_detectadas"], ["[1]", "[2-4]"])
        self.assertFalse(r["citacoes_numericas_suportadas"])
        self.assertFalse(r["conforme"])
        self.assertEqual(r["status"], "CITACOES_NUMERICAS_NAO_SUPORTADAS")
        self.assertTrue(any("Vancouver" in a and "NÃO é suportado" in a for a in r["avisos"]))

        res = rodar_cli(texto, log)
        self.assertEqual(res.returncode, 2)
        self.assertIn("Vancouver", res.stdout)
        self.assertIn("NÃO VERIFICADO", res.stdout)
        self.assertNotIn("RESULTADO: OK", res.stdout)

    def test_mistura_autor_data_e_numerica_nao_e_ok(self):
        log = log_com(fonte("SILVA, João", 2020))
        texto = "Silva (2020) descreve o método [1]."
        r = cc.auditar_citacoes(texto, log)
        self.assertEqual(r["total_citacoes_no_texto"], 1)
        self.assertEqual(r["citacoes_orfas"], [])
        self.assertEqual(r["total_citacoes_numericas_detectadas"], 1)
        self.assertFalse(r["conforme"])
        self.assertEqual(r["status"], "CITACOES_NUMERICAS_NAO_SUPORTADAS")

        res = rodar_cli(texto, log)
        self.assertEqual(res.returncode, 2)
        self.assertIn("Vancouver", res.stdout)
        self.assertIn("NÃO VERIFICADO", res.stdout)
        self.assertNotIn("RESULTADO: OK", res.stdout)


class TestCLI(unittest.TestCase):
    def test_cli_texto_ok(self):
        log = log_com(fonte("SILVA, João", 2020))
        res = rodar_cli("(Silva, 2020) e Silva (2020).", log)
        self.assertEqual(res.returncode, 0)
        self.assertIn("RESULTADO: OK", res.stdout)

    def test_cli_json_ok(self):
        log = log_com(fonte("SILVA, João", 2020))
        res = rodar_cli("(Silva, 2020).", log, "--json")
        self.assertEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertTrue(data["conforme"])
        self.assertEqual(data["status"], "OK")
        self.assertEqual(data["total_citacoes_no_texto"], 1)
        self.assertEqual(data["citacoes_numericas_detectadas"], [])
        self.assertEqual(data["avisos"], [])


if __name__ == "__main__":
    unittest.main()
