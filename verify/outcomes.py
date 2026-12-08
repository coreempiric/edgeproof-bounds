"""Shared outcome rule for incomplete and complete checks."""

from __future__ import annotations


def decide(q, lb: float, ub: float, cex: dict | None) -> str:
    """Classify a bound + optional counterexample.

    proven    — the bound proves the property on the whole box
    disproven — a counterexample was found, or the bound shows every point
                in the box violates the property
    unknown   — bounds do not prove the property and no counterexample was found
    """
    if q.kind == "le":
        if ub <= q.bound + 1e-9:
            return "proven"
        if lb > q.bound + 1e-9:
            return "disproven"
        return "disproven" if cex else "unknown"
    if q.kind in ("ge", "mono"):
        b = 0.0 if q.kind == "mono" else float(q.bound)
        if lb >= b - 1e-9:
            return "proven"
        if ub < b - 1e-9:
            return "disproven"
        return "disproven" if cex else "unknown"
    if q.kind == "range":
        if lb >= q.bound_lo - 1e-9 and ub <= q.bound_hi + 1e-9:
            return "proven"
        if ub < q.bound_lo - 1e-9 or lb > q.bound_hi + 1e-9:
            return "disproven"
        return "disproven" if cex else "unknown"
    raise ValueError(q.kind)
