#!/usr/bin/env python3
"""Build a schema-correct benchmark.json for the skill-spec iteration workspace.

Usage:
    python make_benchmark.py <iteration_dir> [--out benchmark.json]

Reads eval-*/eval_metadata.json (eval_id/eval_name) and
eval-*/{config}/grading.json, then writes benchmark.json in the shape the
skill-creator eval-viewer expects. Time/tokens are omitted (not captured in
this harness); the viewer hides those rows automatically.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def stats(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    n = len(values)
    mean = sum(values) / n
    if n > 1:
        var = sum((x - mean) ** 2 for x in values) / (n - 1)
        std = var ** 0.5
    else:
        std = 0.0
    return {"mean": round(mean, 4), "stddev": round(std, 4),
            "min": round(min(values), 4), "max": round(max(values), 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("iteration_dir")
    ap.add_argument("--out", default=None)
    ap.add_argument("--skill-name", default="skill-spec")
    args = ap.parse_args()

    root = Path(args.iteration_dir)
    runs = []
    for eval_dir in sorted(root.glob("eval-*")):
        meta_path = eval_dir / "eval_metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        eval_id = meta.get("eval_id")
        eval_name = meta.get("eval_name", eval_dir.name)
        for config_dir in sorted(eval_dir.iterdir()):
            if not config_dir.is_dir():
                continue
            grading_path = config_dir / "grading.json"
            if not grading_path.exists():
                continue
            grading = json.loads(grading_path.read_text(encoding="utf-8"))
            summary = grading.get("summary", {})
            runs.append({
                "eval_id": eval_id,
                "eval_name": eval_name,
                "configuration": config_dir.name,
                "run_number": 1,
                "result": {
                    "pass_rate": summary.get("pass_rate", 0.0),
                    "passed": summary.get("passed", 0),
                    "failed": summary.get("failed", 0),
                    "total": summary.get("total", 0),
                    "time_seconds": None,
                    "tokens": None,
                    "tool_calls": None,
                    "errors": 0,
                },
                "expectations": grading.get("expectations", []),
                "notes": [],
            })

    configs = sorted({r["configuration"] for r in runs})
    # Put the skill-bearing config first so the delta reads as "skill vs baseline".
    order = {"with_skill": 0, "new_skill": 0, "old_skill": 1, "without_skill": 2}
    configs.sort(key=lambda c: (order.get(c, 1), c))
    run_summary = {}
    for c in configs:
        rates = [r["result"]["pass_rate"] for r in runs if r["configuration"] == c]
        run_summary[c] = {"pass_rate": stats(rates)}
    if len(configs) >= 2:
        a = run_summary[configs[0]]["pass_rate"]["mean"]
        b = run_summary[configs[1]]["pass_rate"]["mean"]
        run_summary["delta"] = {"pass_rate": f"{a - b:+.4f}"}

    notes = [
        "Pass rate delta is driven entirely by evals 0 and 1; eval 2 (spec-revision) scores 1.0 in BOTH configurations and therefore does not discriminate.",
        "with_skill over-spec case: eval 1 (pure CLI) generated a Design/UX plan although the skill conditions it on a visual interface.",
        "Timing and token data were not exposed by the subagent notifications in this harness, so the time/token rows are omitted.",
        "Assertion wording to fix for iteration 2: eval-1 expectation 3 (CLI baseline spans sections 3 AND 4, not 'seção 4'); eval-1 expectation 5 conflates two outcomes (test-plan present AND no design/UX plan).",
    ]

    benchmark = {
        "metadata": {
            "skill_name": args.skill_name,
            "skill_path": "CODE/skill-spec",
            "executor_model": "opencode/deepseek-v4.1-flash-free",
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evals_run": sorted({r["eval_id"] for r in runs}),
            "runs_per_configuration": 1,
        },
        "runs": runs,
        "run_summary": run_summary,
        "notes": notes,
    }

    out = Path(args.out) if args.out else root / "benchmark.json"
    out.write_text(json.dumps(benchmark, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    for c in configs:
        print(f"  {c}: pass_rate {run_summary[c]['pass_rate']}")


if __name__ == "__main__":
    main()
