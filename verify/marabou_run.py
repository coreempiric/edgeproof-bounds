#!/usr/bin/env python3
"""Marabou complete checks for every query and artifact.

Run with the Marabou venv (no torch required):
  python verify/marabou_run.py

Outcome rule:
  proven    — query is UNSAT (no point in the box violates the property)
  disproven — query is SAT; a counterexample is returned and re-evaluated
              on the numpy (dequantized) model
  unknown   — timeout or solver error

Proofs cover the exported ONNX graph for that artifact. For int8_dequant
that is a float ONNX graph whose weights are dequantized int8 values, not
the TFLite Micro integer kernels.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from maraboupy import Marabou  # noqa: E402

from common.network import NumpyMLP  # noqa: E402
from verify.attack import DifferenceMLP, search_violation  # noqa: E402
from verify.specs import Query, build_queries  # noqa: E402

ART = ROOT / "model" / "artifacts"
OUT = ROOT / "verify" / "results"
DEFAULT_TIMEOUT_S = 20
TIMEOUT_S = DEFAULT_TIMEOUT_S
M_EPS = 1e-5


def _flat(vars_arr):
    return np.array(vars_arr).reshape(-1)


def load_network(path: Path):
    net = Marabou.read_onnx(str(path))
    return net, _flat(net.inputVars[0]), _flat(net.outputVars[0])


def apply_input_box(net, in_vars, lo, hi):
    for i, (l, h) in enumerate(zip(lo, hi)):
        net.setLowerBound(int(in_vars[i]), float(l))
        net.setUpperBound(int(in_vars[i]), float(h))


def solve(net, timeout=TIMEOUT_S):
    options = Marabou.createOptions(timeoutInSeconds=max(int(timeout), 1), verbosity=0, numWorkers=1)
    t0 = time.perf_counter()
    try:
        import signal

        def _alarm(signum, frame):
            raise TimeoutError("wall-clock timeout")

        old = signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(int(timeout) + 5)
        try:
            exit_code, vals, stats = net.solve(filename="", verbose=False, options=options)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
    except TimeoutError:
        return "TIMEOUT", {}, time.perf_counter() - t0
    dt = time.perf_counter() - t0
    return str(exit_code), vals, dt


def extract_cex(vals, in_vars, out_vars):
    inp = [float(vals[int(v)]) for v in in_vars]
    out = [float(vals[int(v)]) for v in out_vars]
    names = ["front", "left", "right", "speed"]
    data = {n: inp[i] for i, n in enumerate(names)}
    if len(inp) > 4:
        data["delta_front"] = inp[4]
    return {"input": data, "solver_output": out[0] if out else None}



def _subquery_worker(onnx_path, lo, hi, mode, bound, conn):
    """Child process: one SAT query. mode is 'le' (y > bound) or 'ge' (y < bound)."""
    try:
        net, iv, ov = load_network(Path(onnx_path))
        apply_input_box(net, iv, lo, hi)
        if mode == "le":
            net.setLowerBound(int(ov[0]), float(bound) + M_EPS)
            net.setUpperBound(int(ov[0]), 100.0)
        else:
            net.setLowerBound(int(ov[0]), -100.0)
            net.setUpperBound(int(ov[0]), float(bound) - M_EPS)
        options = Marabou.createOptions(timeoutInSeconds=TIMEOUT_S, verbosity=0, numWorkers=1)
        t0 = time.perf_counter()
        exit_code, vals, stats = net.solve(filename="", verbose=False, options=options)
        dt = time.perf_counter() - t0
        cex = extract_cex(vals, iv, ov) if str(exit_code).lower() == "sat" else None
        conn.send((str(exit_code), cex, dt))
    except Exception as exc:  # noqa: BLE001
        conn.send(("ERROR", None, 0.0, f"{type(exc).__name__}: {exc}"))
    finally:
        conn.close()


def _run_subquery(onnx_path, lo, hi, mode, bound, timeout=None):
    import multiprocessing as mp
    timeout = TIMEOUT_S if timeout is None else timeout
    ctx = mp.get_context("fork")
    parent, child = ctx.Pipe(False)
    proc = ctx.Process(target=_subquery_worker, args=(str(onnx_path), lo, hi, mode, bound, child))
    proc.start()
    child.close()
    proc.join(timeout + 6)
    if proc.is_alive():
        proc.terminate()
        proc.join(2)
        if proc.is_alive():
            proc.kill()
            proc.join(1)
        return "TIMEOUT", None, float(timeout + 6)
    if parent.poll(0.1):
        msg = parent.recv()
        if len(msg) == 4:
            return msg[0], msg[1], msg[2]
        return msg
    return "TIMEOUT", None, float(timeout + 6)


def check_le(onnx_path, lo, hi, bound, timeout=TIMEOUT_S):
    """SAT iff there exists x in box with y(x) > bound."""
    return _run_subquery(onnx_path, lo, hi, "le", bound, timeout)


def check_ge(onnx_path, lo, hi, bound, timeout=TIMEOUT_S):
    """SAT iff there exists x in box with y(x) < bound."""
    return _run_subquery(onnx_path, lo, hi, "ge", bound, timeout)


def combine_range(lo_code, lo_cex, lo_dt, hi_code, hi_cex, hi_dt):
    dt = lo_dt + hi_dt
    codes = {lo_code.lower(), hi_code.lower()}
    if "sat" in codes:
        cex = lo_cex or hi_cex
        return "disproven", cex, dt, {"y_below_lo": lo_code, "y_above_hi": hi_code}
    if codes == {"unsat"} or codes == {"unsat"}:
        return "proven", None, dt, {"y_below_lo": lo_code, "y_above_hi": hi_code}
    if "unsat" in (lo_code.lower(), hi_code.lower()) and (
        {lo_code.lower(), hi_code.lower()} <= {"unsat", "timeout", "unknown"}
    ):
        # one side proved, the other timed out — cannot claim the full range
        return "unknown", None, dt, {"y_below_lo": lo_code, "y_above_hi": hi_code}
    return "unknown", None, dt, {"y_below_lo": lo_code, "y_above_hi": hi_code}


def run_query(tag: str, q: Query, np_model: NumpyMLP) -> dict:
    if q.kind == "mono":
        onnx_path = ART / f"{tag}_mono.onnx"
        attack_model = DifferenceMLP(np_model)
    else:
        onnx_path = ART / f"{tag}.onnx"
        attack_model = np_model

    # Cheap local search first. A found cex already disproves the property.
    # Marabou is then only needed when the search does not find a violation
    # (to try for a proof, a leftover cex, or a timeout).
    pre = search_violation(
        attack_model, q.box.lo(), q.box.hi(),
        q.kind, q.bound, q.bound_lo, q.bound_hi,
        seed=abs(hash(("m", tag, q.id))) % (2**31),
        restarts=8, steps=25,
    )

    sub = None
    if pre is not None:
        return {
            "id": q.id,
            "property_id": q.property_id,
            "region_id": q.region_id,
            "artifact": tag,
            "tool": "Marabou",
            "tool_version": "maraboupy (venv-marabou), timeout 20 s per subquery",
            "artifact_covers": tag,
            "kind": q.kind,
            "epsilon": q.epsilon,
            "box": {"lo": q.box.lo(), "hi": q.box.hi()},
            "result": "disproven",
            "exit_code": "pre_search",
            "subqueries": None,
            "time_s": 0.0,
            "counterexample": pre,
            "error": None,
            "timeout_s": TIMEOUT_S,
        }

    try:
        if q.kind == "le":
            code, cex, dt = check_le(onnx_path, q.box.lo(), q.box.hi(), q.bound)
            result = {"sat": "disproven", "unsat": "proven"}.get(code.lower(), "unknown")
        elif q.kind in ("ge", "mono"):
            b = 0.0 if q.kind == "mono" else float(q.bound)
            code, cex, dt = check_ge(onnx_path, q.box.lo(), q.box.hi(), b)
            result = {"sat": "disproven", "unsat": "proven"}.get(code.lower(), "unknown")
        elif q.kind == "range":
            c1, x1, d1 = check_ge(onnx_path, q.box.lo(), q.box.hi(), q.bound_lo)
            c2, x2, d2 = check_le(onnx_path, q.box.lo(), q.box.hi(), q.bound_hi)
            result, cex, dt, sub = combine_range(c1, x1, d1, c2, x2, d2)
            code = f"below:{c1},above:{c2}"
        else:
            raise ValueError(q.kind)
        err = None
    except Exception as exc:  # noqa: BLE001
        code, cex, dt, result = "ERROR", None, 0.0, "unknown"
        err = f"{type(exc).__name__}: {exc}"

    if result != "disproven" and pre is not None:
        result = "disproven"
        cex = pre
        code = (code or "") + "+pre_search"

    # Cross-check a solver "proven" (UNSAT) against the numpy artifact.
    # Marabou can return unsound UNSAT on some box queries for this graph
    # (a concrete point may still violate). A found violation wins.
    if result == "proven":
        post = search_violation(
            attack_model, q.box.lo(), q.box.hi(),
            q.kind, q.bound, q.bound_lo, q.bound_hi,
            seed=abs(hash(("post", tag, q.id))) % (2**31),
            restarts=12, steps=40,
        )
        if post is not None:
            result = "disproven"
            cex = post
            code = (code or "") + "+concrete_cex_overrides_unsat"

    # If Marabou says SAT, re-evaluate on the numpy model so the reported
    # output is from the same artifact the rest of the demo uses.
    if cex is not None and "input" in cex:
        inp = cex["input"]
        vec = [inp["front"], inp["left"], inp["right"], inp["speed"]]
        if "delta_front" in inp:
            vec.append(inp["delta_front"])
            y = float(DifferenceMLP(np_model)(np.array(vec)).ravel()[0])
        else:
            y = float(np_model.predict_one(*vec[:4]))
        cex = dict(cex)
        cex["model_output"] = y

    return {
        "id": q.id,
        "property_id": q.property_id,
        "region_id": q.region_id,
        "artifact": tag,
        "tool": "Marabou",
        "tool_version": "maraboupy (venv-marabou), timeout 20 s per subquery",
        "artifact_covers": tag,
        "kind": q.kind,
        "epsilon": q.epsilon,
        "box": {"lo": q.box.lo(), "hi": q.box.hi()},
        "result": result,
        "exit_code": code,
        "subqueries": sub,
        "time_s": round(dt, 4),
        "counterexample": cex,
        "error": err,
        "timeout_s": TIMEOUT_S,
    }


def main() -> None:
    global TIMEOUT_S
    p = argparse.ArgumentParser()
    p.add_argument("--artifacts", nargs="*", default=["float", "int8_dequant", "prune50", "prune80"])
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    args = p.parse_args()
    TIMEOUT_S = args.timeout
    OUT.mkdir(parents=True, exist_ok=True)
    queries = build_queries()
    if args.limit:
        queries = queries[: args.limit]
    all_rows = []
    for tag in args.artifacts:
        print(f"=== Marabou  artifact={tag}  queries={len(queries)} ===")
        np_model = NumpyMLP.from_json(ART / f"{tag}.json")
        rows = []
        for i, q in enumerate(queries, 1):
            row = run_query(tag, q, np_model)
            rows.append(row)
            all_rows.append(row)
            print(f"  [{i:3d}/{len(queries)}] {q.id:40s}  {row['result']:10s}  "
                  f"{row.get('exit_code')}  {row['time_s']:.3f}s", flush=True)
            path = OUT / f"marabou_{tag}.json"
            path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (OUT / "marabou_all.json").write_text(json.dumps(all_rows, indent=2), encoding="utf-8")
    print("wrote", OUT / "marabou_all.json")


if __name__ == "__main__":
    main()
