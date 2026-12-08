#!/usr/bin/env python3
"""α-CROWN / auto_LiRPA bounds for every query and artifact.

Outcome rule (honest, incomplete unless a counterexample is found):
  proven    — the bound proves the property on the whole box
  disproven — a counterexample was found (PGD / sampling) or the bound
              shows every point in the box violates the property
  unknown   — bounds do not prove the property and no counterexample was found

This script covers the PyTorch module (float, pruned, or int8-dequant weights
loaded as float32). It does not cover TFLite Micro integer kernels.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from auto_LiRPA import BoundedModule, BoundedTensor  # noqa: E402
from auto_LiRPA.perturbations import PerturbationLpNorm  # noqa: E402

from common.network import NumpyMLP  # noqa: E402
from model.train import SpeedNet, load_numpy_into_torch  # noqa: E402
from verify.attack import DifferenceMLP, search_violation  # noqa: E402
from verify.outcomes import decide  # noqa: E402
from verify.specs import Query, build_queries  # noqa: E402

ART = ROOT / "model" / "artifacts"
OUT = ROOT / "verify" / "results"
METHOD = "CROWN-Optimized"  # α-CROWN
DEVICE = "cpu"


class MonoNet(nn.Module):
    """y(front+δ, …) − y(front, …). Input is 5-D."""

    def __init__(self, net: SpeedNet):
        super().__init__()
        self.net = net

    def forward(self, z):
        x = z[:, 0:4]
        delta = z[:, 4:5]
        xp = torch.cat([x[:, 0:1] + delta, x[:, 1:4]], dim=1)
        return self.net(xp) - self.net(x)


def load_artifact(tag: str) -> tuple[SpeedNet, NumpyMLP]:
    np_model = NumpyMLP.from_json(ART / f"{tag}.json")
    tm = load_numpy_into_torch(np_model, SpeedNet())
    tm.eval()
    return tm, np_model


def crown_bounds(module: nn.Module, lo: list[float], hi: list[float]
                 ) -> tuple[float, float, float]:
    lo_t = torch.tensor([lo], dtype=torch.float32)
    hi_t = torch.tensor([hi], dtype=torch.float32)
    x0 = 0.5 * (lo_t + hi_t)
    dummy = torch.zeros_like(x0)
    bounded = BoundedModule(module, dummy, device=DEVICE)
    ptb = PerturbationLpNorm(norm=np.inf, x_L=lo_t, x_U=hi_t)
    bx = BoundedTensor(x0, ptb)
    t0 = time.perf_counter()
    lb, ub = bounded.compute_bounds(x=(bx,), method=METHOD)
    dt = time.perf_counter() - t0
    return float(lb.reshape(-1)[0].item()), float(ub.reshape(-1)[0].item()), dt


def run_query(tag: str, tm: SpeedNet, np_model: NumpyMLP, q: Query) -> dict:
    if q.kind == "mono":
        module: nn.Module = MonoNet(tm)
        attack_model = DifferenceMLP(np_model)
    else:
        module = tm
        attack_model = np_model
    try:
        lb, ub, dt = crown_bounds(module, q.box.lo(), q.box.hi())
        err = None
    except Exception as exc:  # noqa: BLE001 — report and continue
        lb = ub = None
        dt = 0.0
        err = f"{type(exc).__name__}: {exc}"
    cex = None
    if err is None:
        need_search = True
        if q.kind == "le" and ub is not None and ub <= q.bound + 1e-9:
            need_search = False
        if q.kind in ("ge", "mono") and lb is not None and lb >= -1e-9 and (
            q.kind == "mono" or lb >= q.bound - 1e-9
        ):
            need_search = False
        if q.kind == "range" and lb is not None and ub is not None:
            if lb >= q.bound_lo - 1e-9 and ub <= q.bound_hi + 1e-9:
                need_search = False
        if need_search:
            cex = search_violation(
                attack_model, q.box.lo(), q.box.hi(),
                q.kind, q.bound, q.bound_lo, q.bound_hi,
                seed=abs(hash((tag, q.id))) % (2**31),
            )
    result = "unknown" if err else decide(q, lb, ub, cex)
    return {
        "id": q.id,
        "property_id": q.property_id,
        "region_id": q.region_id,
        "artifact": tag,
        "tool": "alpha-CROWN",
        "tool_version": "auto_LiRPA 0.8.0 (CROWN-Optimized / α-CROWN)",
        "artifact_covers": tag,
        "kind": q.kind,
        "epsilon": q.epsilon,
        "box": {"lo": q.box.lo(), "hi": q.box.hi()},
        "lb": lb,
        "ub": ub,
        "result": result,
        "time_s": round(dt, 4),
        "counterexample": cex,
        "error": err,
        "method": METHOD,
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--artifacts", nargs="*", default=["float", "int8_dequant", "prune50", "prune80"])
    p.add_argument("--limit", type=int, default=0)
    args = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    queries = build_queries()
    if args.limit:
        queries = queries[: args.limit]
    all_rows = []
    for tag in args.artifacts:
        print(f"=== CROWN  artifact={tag}  queries={len(queries)} ===")
        tm, np_model = load_artifact(tag)
        rows = []
        for i, q in enumerate(queries, 1):
            row = run_query(tag, tm, np_model, q)
            rows.append(row)
            all_rows.append(row)
            print(f"  [{i:3d}/{len(queries)}] {q.id:40s}  {row['result']:10s}  "
                  f"lb={row['lb']} ub={row['ub']}  {row['time_s']:.3f}s")
        path = OUT / f"crown_{tag}.json"
        path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (OUT / "crown_all.json").write_text(json.dumps(all_rows, indent=2), encoding="utf-8")
    print("wrote", OUT / "crown_all.json")


if __name__ == "__main__":
    main()
