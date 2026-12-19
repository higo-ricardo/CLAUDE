"""
validar_tema.py — gate mecânico do Passo 2.5 (validação do tema).

Lê `validacao_tema.json` (schema em template/validacao_tema.schema.json) e
confere COMPLETUDE e CONSISTÊNCIA da validação dos 7 critérios:
  1 relevância · 2 problema · 3 originalidade · 4 fundamentação
  5 metodologia · 6 viabilidade · 7 alinhamento

O que o script verifica: todos os critérios presentes, veredito válido,
evidência não vazia, ajuste descrito quando veredito = ajustar, buscas de
duplicidade registradas (originalidade), fonte da informação declarada
(viabilidade/alinhamento — evita preenchimento por suposição) e confirmação
do usuário. Opcionalmente exige que o ciclo de pesquisa tenha passado.

O que NÃO verifica: se o julgamento está certo. Isso é do agente validador
e do usuário.

Uso:
  python3 validar_tema.py validacao_tema.json [validacao_ciclo_pesquisa.json]
Saída: relatório JSON; exit 0 só se ok.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

CRITERIOS = ["relevancia", "problema", "originalidade", "fundamentacao",
             "metodologia", "viabilidade", "alinhamento"]
VEREDITOS = {"ok", "ajustar", "inviavel"}
MIN_EVIDENCIA = 40          # caracteres — evita "ok, tudo certo"
MIN_BUSCAS_DUPLICIDADE = 2  # ex.: CAPES + BDTD
FONTES_INFO = {"usuario", "fonte_publica"}
CAMPOS_EXTRAS = {
    "problema": ["pergunta_pesquisa"],
    "originalidade": ["trabalhos_mais_proximos", "contribuicao"],
    "metodologia": ["abordagem_prevista"],
}


def _txt(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def validar_tema(dados: dict, ciclo: dict | None = None) -> dict:
    criterios, pendencias = {}, []

    for nome in CRITERIOS:
        c = dados.get(nome)
        probs: list[str] = []
        if not isinstance(c, dict):
            criterios[nome] = {"ok": False, "veredito": None, "problemas": ["critério ausente"]}
            continue

        veredito = c.get("veredito")
        if veredito not in VEREDITOS:
            probs.append(f"veredito inválido: {veredito!r} (use ok | ajustar | inviavel)")
        if len(_txt(c.get("evidencia"))) < MIN_EVIDENCIA:
            probs.append(f"evidência ausente ou curta demais (mínimo {MIN_EVIDENCIA} caracteres)")
        if veredito == "ajustar" and not _txt(c.get("ajuste_necessario")):
            probs.append("veredito 'ajustar' exige descrever o ajuste_necessario")
        for campo in CAMPOS_EXTRAS.get(nome, []):
            if not _txt(c.get(campo)):
                probs.append(f"campo obrigatório vazio: {campo}")
        if nome == "originalidade":
            buscas = [b for b in (c.get("buscas_duplicidade") or []) if _txt(b)]
            if len(buscas) < MIN_BUSCAS_DUPLICIDADE:
                probs.append(f"registre ao menos {MIN_BUSCAS_DUPLICIDADE} buscas de duplicidade (encontradas: {len(buscas)})")
        if nome in ("viabilidade", "alinhamento") and c.get("fonte_informacao") not in FONTES_INFO:
            probs.append("declare fonte_informacao (usuario | fonte_publica) — nunca presumir")

        # bloqueios de conteúdo (não são erro de preenchimento)
        if veredito == "inviavel":
            pendencias.append(f"{nome}: INVIÁVEL — não seguir para a redação; propor outro recorte ao usuário")
        elif veredito == "ajustar":
            pendencias.append(f"{nome}: ajustar — {_txt(c.get('ajuste_necessario')) or '(descrever)'}")

        criterios[nome] = {"ok": not probs and veredito == "ok", "veredito": veredito, "problemas": probs}

    if ciclo is not None and not ciclo.get("ok"):
        criterios.setdefault("fundamentacao", {"ok": False, "veredito": None, "problemas": []})
        criterios["fundamentacao"]["ok"] = False
        criterios["fundamentacao"]["problemas"].append("ciclo de pesquisa não passou em validar_ciclo_pesquisa.py")

    if dados.get("confirmado_pelo_usuario") is not True:
        pendencias.append("falta a confirmação do usuário (confirmado_pelo_usuario: true)")

    vereditos = [c["veredito"] for c in criterios.values()]
    if "inviavel" in vereditos:
        geral = "inviavel"
    elif any(c["problemas"] for c in criterios.values()) or any(v is None for v in vereditos):
        geral = "incompleto"   # registro com campos faltando — não é um 'ok' de mérito
    elif "ajustar" in vereditos:
        geral = "ajustar"
    else:
        geral = "ok"

    ok = all(c["ok"] for c in criterios.values()) and dados.get("confirmado_pelo_usuario") is True
    return {"ok": ok, "veredito_geral": geral, "criterios": criterios, "pendencias": pendencias}


def validar_arquivos(tema_path: str, ciclo_path: str | None = None) -> dict:
    dados = json.loads(Path(tema_path).read_text(encoding="utf-8"))
    ciclo = json.loads(Path(ciclo_path).read_text(encoding="utf-8")) if ciclo_path else None
    return validar_tema(dados, ciclo)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    rel = validar_arquivos(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps(rel, ensure_ascii=False, indent=2))
    sys.exit(0 if rel["ok"] else 1)
