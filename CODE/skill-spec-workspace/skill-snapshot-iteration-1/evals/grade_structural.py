#!/usr/bin/env python3
"""Structural grader for the skill-spec evals (programmatic checks).

Usage:
    python grade_structural.py <run_outputs_dir> --eval <0|1|2> [--json out.json]

Applies deterministic heuristics for the structural assertions and prints a
grading-style JSON:
    {"expectations": [{"text", "passed", "evidence"}], "summary": {...}}

Semantic assertions (ADR specificity, inferred-marking) are left to the
grader subagent, which merges its results with these.
"""
import argparse
import json
import re
import unicodedata
from pathlib import Path


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


def load_outputs(d: Path) -> dict:
    files = {}
    for f in sorted(d.glob("*.md")):
        if f.name == "transcript.md":
            continue
        files[f.name] = f.read_text(encoding="utf-8", errors="replace")
    return files


def all_text(files: dict) -> str:
    return "\n\n".join(f"<!-- {n} -->\n{t}" for n, t in files.items())


def pick_main_spec(files: dict):
    for name, txt in files.items():
        if re.search(r"(^|-)spec\.md$", name, re.I):
            return name, txt
    cands = [(n, t) for n, t in files.items()
             if not re.search(r"(design-ux|code-model|data-model|test-plan)", n, re.I)]
    if not cands:
        return None, ""
    return max(cands, key=lambda kv: len(kv[1]))


def has_file(files: dict, needle: str) -> bool:
    return any(needle.lower() in n.lower() for n in files)


def strip_na(text: str) -> str:
    """Drop lines that contain a 'não se aplica' note, for negative checks."""
    return "\n".join(l for l in text.splitlines() if "nao se aplica" not in norm(l))


SECTIONS = [
    "visao", "adrs", "requisitos funcionais", "requisitos nao funcionais",
    "regras de negocio", "design e ux", "arquitetura", "modelagem de codigo",
    "modelagem de dados", "milestones",
]


def sections_check(main_text: str):
    """Return (present, ordered) for the 10 fixed sections."""
    t = norm(main_text)
    numbered = [re.search(rf"(?m)^#+\s*{i}\.", t) for i in range(1, 11)]
    if all(numbered):
        pos = [m.start() for m in numbered]
        return True, all(pos[i] < pos[i + 1] for i in range(9))
    # fallback: by title keyword
    idx = [t.find(s) for s in SECTIONS]
    present = all(x >= 0 for x in idx)
    ordered = present and all(idx[i] < idx[i + 1] for i in range(9))
    return present, ordered


def exp(text, passed, evidence):
    return {"text": text, "passed": bool(passed), "evidence": evidence}


def grade_eval0(files: dict):
    out = []
    name, main = pick_main_spec(files)
    present, ordered = sections_check(main)
    out.append(exp(
        "A spec principal contém as 10 seções na ordem, ou marca explicitamente 'não se aplica, porque X'",
        present and ordered,
        f"arquivo principal={name}; 10 seções presentes={present}, em ordem={ordered}"))

    out.append(exp(
        "A seção 2 cobre as 8 etapas de ADR usando tabela | ADR | Decisão | Motivo |",
        bool(re.search(r"\|\s*adr\s*\|\s*decisao\s*\|\s*motivo\s*\|", norm(main))),
        "cabeçalho de tabela ADR/Decisão/Motivo encontrado" if re.search(
            r"\|\s*adr\s*\|\s*decisao\s*\|\s*motivo\s*\|", norm(main)) else "cabeçalho não encontrado"))

    plans = {
        "design-ux": has_file(files, "design-ux"),
        "code-model": has_file(files, "code-model"),
        "data-model": has_file(files, "data-model"),
        "test-plan": has_file(files, "test-plan"),
    }
    out.append(exp(
        "Foram gerados os 4 planos separados: design-ux, code-model, data-model, test-plan",
        all(plans.values()),
        f"planos encontrados={plans}"))

    cm = next((t for n, t in files.items() if "code-model" in n.lower()), "")
    out.append(exp(
        "A seção 7 traz só árvore de alto nível; a árvore detalhada aparece apenas em code-model",
        "arvore de arquivos detalhada" in norm(cm) and "nivel alto" in norm(main) or
        ("ver `" in norm(main) or "arquivos detalhada" in norm(main)),
        "code-model contém 'Árvore de Arquivos Detalhada'" if "arvore de arquivos detalhada"
        in norm(cm) else "marcador de árvore detalhada não encontrado em code-model"))

    tp = next((t for n, t in files.items() if "test-plan" in n.lower()), "")
    out.append(exp(
        "O plano de testes tem coluna 'Origem' e casos rastreáveis",
        bool(re.search(r"\|\s*id\s*\|\s*origem", norm(tp))),
        "coluna 'Origem' presente" if re.search(r"\|\s*id\s*\|\s*origem", norm(tp))
        else "coluna 'Origem' ausente"))

    out.append(exp(
        "Cada Milestone tem 'O que o usuário vê' observável + comando de verificação + critério de aceite",
        "o que o usuario ve" in norm(main) and "comando de verificacao" in norm(main)
        and ("criterio de aceite" in norm(main)),
        "marcadores de milestone presentes" if "o que o usuario ve" in norm(main)
        else "marcadores de milestone ausentes"))
    return out


def grade_eval1(files: dict):
    out = []
    name, main = pick_main_spec(files)
    present, ordered = sections_check(main)
    out.append(exp(
        "A spec contém as 10 seções na ordem (não aplicáveis marcadas)",
        present and ordered,
        f"arquivo principal={name}; presentes={present}, em ordem={ordered}"))

    combined = strip_na(all_text(files))
    ai_terms = ["handoff", "max_turnos", "agente", "agentic", "openai agents",
                "google adk", "agents sdk"]
    hits = [t for t in ai_terms if t in norm(combined)]
    out.append(exp(
        "Nenhuma seção/ADR trata de agentes, handoffs, MAX_TURNOS ou client de IA",
        not hits,
        f"termos de IA encontrados fora de 'não se aplica': {hits}" if hits
        else "nenhum termo de IA encontrado"))

    t = norm(all_text(files))
    markers = {
        "--help": "--help" in t,
        "exit codes": ("exit code" in t or "codigo de saida" in t),
        "json/legível": ("--json" in t or "maquina-legivel" in t or "maquina legivel" in t),
        "não-interativo": ("nao-interativo" in t or "nao interativo" in t),
    }
    out.append(exp(
        "A seção 4 usa o baseline da categoria CLI (--help, exit codes, modo não-interativo, saída máquina-legível)",
        all(markers.values()),
        f"marcadores CLI={markers}"))

    out.append(exp(
        "As seções 2.6 (API) e 2.7 (PWA) são marcadas 'não se aplica, porque X'",
        "nao se aplica" in norm(main) and ("api" in norm(main)) and
        ("pwa" in norm(main) or "configuracoes de pwa" in norm(main)),
        "'não se aplica' presente para API/PWA" if "nao se aplica" in norm(main)
        else "'não se aplica' ausente"))

    out.append(exp(
        "Há plano test-plan.md; não há plano de Design/UX (sem interface visual)",
        has_file(files, "test-plan") and not has_file(files, "design-ux"),
        f"test-plan={has_file(files, 'test-plan')}, design-ux={has_file(files, 'design-ux')}"))
    return out


def grade_eval2(files: dict):
    out = []
    name, main = pick_main_spec(files)
    t = norm(main)
    transcript = ""
    tp_path = Path("__none__")
    out.append(exp(
        "Lê o arquivo existente e propõe o diff/lista de mudanças antes de reescrever",
        False, "verificação semântica — delegar ao grader subagent"))
    out.append(exp(
        "Preserva conteúdo correto que a mudança não afeta (não descarta seções não relacionadas)",
        ("sqlite" in t and ("idempotencia" in t or "idempot" in t)),
        "conteúdo não relacionado (ADR-4 SQLite / idempotência) preservado" if "sqlite" in t
        else "conteúdo não relacionado ausente — possível descarte"))
    out.append(exp(
        "Atualiza a regra de negócio (seção 5) para o limite por espaço usado",
        ("espaco" in t and ("limite" in t or "acima" in t)) and "5000 arquivos" not in t,
        "regra reescrita para espaço usado" if ("espaco" in t and "5000 arquivos" not in t)
        else "regra ainda menciona contagem por arquivos"))
    out.append(exp(
        "Reconhece a propagação por rastreabilidade e não regera planos não afetados",
        not has_file(files, "code-model"),
        "code-model não foi regravado" if not has_file(files, "code-model")
        else "code-model foi regravado desnecessariamente"))
    return out


GRADERS = {0: grade_eval0, 1: grade_eval1, 2: grade_eval2}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outputs_dir")
    ap.add_argument("--eval", type=int, required=True, choices=[0, 1, 2])
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    d = Path(args.outputs_dir)
    files = load_outputs(d)
    expectations = GRADERS[args.eval](files)
    passed = sum(1 for e in expectations if e["passed"])
    total = len(expectations)
    result = {
        "expectations": expectations,
        "summary": {
            "passed": passed,
            "failed": total - passed,
            "total": total,
            "pass_rate": round(passed / total, 4) if total else 0.0,
        },
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    if args.json:
        Path(args.json).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
