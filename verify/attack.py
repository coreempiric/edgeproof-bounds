"""Local search for a counterexample inside a box (numpy, no torch required)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.network import NumpyMLP  # noqa: E402


def _finite_grad(model: NumpyMLP, x: np.ndarray, eps: float = 1e-4) -> np.ndarray:
    g = np.zeros_like(x)
    for i in range(x.size):
        e = np.zeros_like(x)
        e[i] = eps
        yp = float(model(x + e).ravel()[0])
        ym = float(model(x - e).ravel()[0])
        g[i] = (yp - ym) / (2 * eps)
    return g


def _clip(x: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    return np.minimum(hi, np.maximum(lo, x))


def search_violation(model: NumpyMLP, lo: list[float], hi: list[float],
                     kind: str, bound: float | None, bound_lo: float | None,
                     bound_hi: float | None, seed: int = 0,
                     restarts: int = 16, steps: int = 40,
                     step_frac: float = 0.25) -> dict | None:
    """Return a cex dict or None.

    For kind == 'le' we try to push y above `bound`.
    For kind == 'ge' / 'mono' we try to push y below `bound` (0 for mono).
    For kind == 'range' we try to push y outside [bound_lo, bound_hi].
    For mono the model must be the 5-input difference network.
    """
    lo_a = np.asarray(lo, dtype=np.float64)
    hi_a = np.asarray(hi, dtype=np.float64)
    span = np.maximum(hi_a - lo_a, 1e-9)
    rng = np.random.default_rng(seed)

    def objective(y: float) -> float:
        # Positive means a violation.
        if kind == "le":
            return y - float(bound)
        if kind in ("ge", "mono"):
            return float(bound) - y
        # range: distance outside the interval
        if y < bound_lo:
            return float(bound_lo) - y
        if y > bound_hi:
            return y - float(bound_hi)
        return 0.0

    best_x = None
    best_y = None
    best_obj = -1e9
    starts = [0.5 * (lo_a + hi_a)]
    # Every corner of the box. Violations often sit on a bound.
    n = lo_a.size
    for bits in range(1 << n):
        starts.append(np.where((bits >> np.arange(n)) & 1, hi_a, lo_a))
    starts += [lo_a + rng.random(lo_a.shape) * span for _ in range(restarts - 1)]

    for x0 in starts:
        x = _clip(x0.copy(), lo_a, hi_a)
        for _ in range(steps):
            y = float(model(x).ravel()[0])
            obj = objective(y)
            if obj > best_obj:
                best_obj, best_x, best_y = obj, x.copy(), y
            if obj > 1e-9:
                return _pack(x, y, kind, bound, bound_lo, bound_hi)
            # Ascent on the violation objective via finite differences of y,
            # flipped when we want to decrease y.
            g = _finite_grad(model, x)
            if kind in ("ge", "mono"):
                g = -g
            elif kind == "range":
                if y < (bound_lo + bound_hi) / 2:
                    g = -g
            x = _clip(x + step_frac * span * np.sign(g), lo_a, hi_a)

    if best_obj > 1e-9 and best_x is not None:
        return _pack(best_x, best_y, kind, bound, bound_lo, bound_hi)
    return None


def _pack(x, y, kind, bound, bound_lo, bound_hi) -> dict:
    names = ["front", "left", "right", "speed"]
    inp = {n: float(v) for n, v in zip(names, x[:4])}
    if x.size > 4:
        inp["delta_front"] = float(x[4])
    return {
        "input": inp,
        "model_output": float(y),
        "kind": kind,
        "bound": bound,
        "bound_lo": bound_lo,
        "bound_hi": bound_hi,
    }


class DifferenceMLP(NumpyMLP):
    """y(x_front+δ, …) − y(x) using a 4-input MLP."""

    def __init__(self, base: NumpyMLP):
        super().__init__(base.weights, base.biases)
        self.base = base

    def __call__(self, z: np.ndarray) -> np.ndarray:
        z = np.asarray(z, dtype=np.float64)
        one = z.ndim == 1
        if one:
            z = z.reshape(1, -1)
        x = z[:, :4].copy()
        xp = x.copy()
        xp[:, 0] = x[:, 0] + z[:, 4]
        out = self.base(xp) - self.base(x)
        return out.reshape(1, 1) if one else out
