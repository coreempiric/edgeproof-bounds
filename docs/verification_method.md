# Verification method

Edgeproof Bounds · CoreEmpiric. Small models. Proven limits.

## Tools

| Tool | Version / entry | Role |
|---|---|---|
| α-CROWN (auto_LiRPA) | auto_LiRPA 0.8.0, method `CROWN-Optimized` | Incomplete bounds on the PyTorch module. Fast. |
| Local search | Finite-difference PGD from the box centre, all corners, and random restarts | Finds concrete counterexamples. |
| Marabou | maraboupy, 20 s timeout per subquery | Complete SAT/UNSAT on the exported ONNX graph, then cross-checked. |

Run α-CROWN with a Python that has PyTorch and auto_LiRPA. Run Marabou with a Python that has maraboupy (often a separate environment). Set `EDGEPROOF_PY_ML` and `EDGEPROOF_PY_MARABOU` if those are not the current interpreter. The scripts do not vendor the tools.

## Outcome rule

For every query, the recorded outcome is one of:

- **proven** — the bound or a solver UNSAT shows the property holds on the whole box, *and* a concrete search did not find a violation.
- **disproven** — a concrete counterexample was evaluated on the artifact, or the bound shows every point in the box violates the property.
- **unknown** — the bound does not prove the property, the solver timed out or errored, and no counterexample was found.

A concrete violation always wins over a solver UNSAT. Marabou can return unsound UNSAT on some box queries for this ONNX graph (a known point may still violate). Those rows are recorded as disproven when the numpy (or dequantized) model confirms the point, and the exit code is annotated `+concrete_cex_overrides_unsat`.

## What each proof covers

- `float`, `prune50`, `prune80`: the float PyTorch module and the exported float ONNX.
- `int8_dequant`: a float ONNX graph whose weights are the dequantized int8 values. This is **not** a proof of the TFLite Micro integer kernels, of on-target rounding, or of the compiled firmware.
- No proof is a guarantee for the whole system. The gate is the runtime safety layer.

## How to reproduce

From the repo root:

```bash
# Train and export, then run both tools and merge the table
python verify/run_all.py

# Or, if artifacts already exist:
python verify/run_all.py --skip-train
```

Individual steps:

```bash
python model/train.py
python model/export.py
python verify/crown_run.py
python verify/marabou_run.py          # use the Marabou interpreter if it differs
python verify/run_all.py --merge-only
```

Results land in `verify/results/results.json` and `verify/results/table.json`. The merged table is what the dashboard and the PDF report read.

## Encoding

- P-STOP on a box with front already below 0.50 m: ask whether there exists x in the box with y(x) > 0.02. UNSAT is a proof; SAT is a counterexample.
- P-RANGE: two subqueries, y < 0 and y > 2.00, then a concrete cross-check.
- P-MONO: the 5-input difference network; ask whether there exists a point with y_δ < 0.
