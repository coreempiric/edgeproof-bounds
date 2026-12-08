#!/usr/bin/env python3
"""Train, export, run both verifiers, and merge a results table.

Uses the current Python for training, α-CROWN, and export, and a second
interpreter for Marabou when it lives in a different environment.

Override with EDGEPROOF_PY_ML and EDGEPROOF_PY_MARABOU if needed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import config as C  # noqa: E402
from verify.specs import PROPERTY_TEXT  # noqa: E402

def _python(env_name: str, *fallbacks: str) -> str:
    listed = os.environ.get(env_name)
    if listed:
        return listed
    for path in fallbacks:
        if path and Path(path).exists():
            return path
    return sys.executable if env_name == "EDGEPROOF_PY_ML" else (shutil.which("python3") or sys.executable)


PY_ML = _python(
    "EDGEPROOF_PY_ML",
    "/workspace/venv-vsite-ml/bin/python",
)
PY_MAR = _python(
    "EDGEPROOF_PY_MARABOU",
    "/workspace/venv-marabou/bin/python",
)
OUT = ROOT / "verify" / "results"


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=str(ROOT))


def merge() -> dict:
    rows = []
    for name in ("crown_all.json", "marabou_all.json"):
        path = OUT / name
        if path.exists():
            rows.extend(json.loads(path.read_text(encoding="utf-8")))
    # Pick a preferred counterexample for the simulator: a P-STOP disproof
    # on the float model, falling back to any P-STOP disproof.
    cex_list = [
        r for r in rows
        if r.get("result") == "disproven" and r.get("property_id") == "P-STOP"
        and r.get("counterexample")
    ]
    preferred = next((r for r in cex_list if r["artifact"] == "float"), None)
    if preferred is None and cex_list:
        preferred = cex_list[0]

    def count_for(tool=None, artifact=None, property_id=None, epsilon="any"):
        def ok(r):
            if tool and r.get("tool") != tool:
                return False
            if artifact and r.get("artifact") != artifact:
                return False
            if property_id and r.get("property_id") != property_id:
                return False
            if epsilon != "any":
                if epsilon is None and r.get("epsilon") is not None:
                    return False
                if epsilon is not None and r.get("epsilon") != epsilon:
                    return False
            return True
        c = Counter(r["result"] for r in rows if ok(r))
        return {
            "proven": c.get("proven", 0),
            "disproven": c.get("disproven", 0),
            "unknown": c.get("unknown", 0),
            "total": sum(c.values()),
        }

    summary = {
        "tools": {
            "alpha-CROWN": "auto_LiRPA 0.8.0, method CROWN-Optimized (α-CROWN)",
            "Marabou": "maraboupy, 20 s timeout per subquery",
        },
        "artifact_labels": C.ARTIFACT_LABELS,
        "artifact_proof_covers": C.ARTIFACT_PROOF_COVERS,
        "properties": PROPERTY_TEXT,
        "overall": count_for(),
        "by_artifact": {a: count_for(artifact=a) for a in C.ARTIFACTS},
        "by_tool": {
            "alpha-CROWN": count_for(tool="alpha-CROWN"),
            "Marabou": count_for(tool="Marabou"),
        },
        "by_property_artifact": {
            f"{p}/{a}": count_for(artifact=a, property_id=p)
            for p in ("P-STOP", "P-RANGE", "P-MONO")
            for a in C.ARTIFACTS
        },
        "by_epsilon_pstop": {
            f"{a}/eps_{eps}": count_for(artifact=a, property_id="P-STOP", epsilon=eps)
            for a in C.ARTIFACTS
            for eps in (0.02, 0.05, 0.10)
        },
        "preferred_counterexample": preferred,
        "rows": rows,
    }
    (OUT / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    # Slim table for the dashboard.
    table = []
    for r in rows:
        table.append({
            "id": r["id"],
            "property_id": r["property_id"],
            "region_id": r["region_id"],
            "artifact": r["artifact"],
            "tool": r["tool"],
            "epsilon": r.get("epsilon"),
            "result": r["result"],
            "time_s": r.get("time_s"),
            "lb": r.get("lb"),
            "ub": r.get("ub"),
            "exit_code": r.get("exit_code"),
            "counterexample": r.get("counterexample"),
            "box": r.get("box"),
        })
    (OUT / "table.json").write_text(json.dumps(table, indent=2), encoding="utf-8")
    print("merged", len(rows), "rows  overall", summary["overall"])
    return summary


def main() -> None:
    train = "--skip-train" not in sys.argv
    if train:
        run([PY_ML, str(ROOT / "model" / "train.py")])
        run([PY_ML, str(ROOT / "model" / "export.py")])
    run([PY_ML, str(ROOT / "verify" / "crown_run.py")])
    run([PY_MAR, str(ROOT / "verify" / "marabou_run.py")])
    merge()


if __name__ == "__main__":
    if "--merge-only" in sys.argv:
        merge()
    else:
        main()
