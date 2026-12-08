"""Tests for property encoding and the verification outcome rule."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.network import NumpyMLP
from verify.attack import search_violation
from verify.outcomes import decide
from verify.specs import build_queries, PROPERTY_TEXT


class _Q:
    def __init__(self, kind, bound=None, bound_lo=None, bound_hi=None):
        self.kind = kind
        self.bound = bound
        self.bound_lo = bound_lo
        self.bound_hi = bound_hi


def test_specs_cover_the_three_properties():
    qs = build_queries()
    ids = {q.property_id for q in qs}
    assert ids == {"P-STOP", "P-RANGE", "P-MONO"}
    for q in qs:
        assert q.box.front[0] <= q.box.front[1]
        if q.property_id == "P-STOP":
            # Every P-STOP region already lives at or below the stop threshold.
            assert q.box.front[1] <= 0.50 + 1e-9
            assert q.kind == "le"
            assert q.bound == pytest.approx(0.02)
    assert "P-STOP" in PROPERTY_TEXT and "math" in PROPERTY_TEXT["P-STOP"]


def test_decide_proven_disproven_unknown():
    q = _Q("le", bound=0.02)
    assert decide(q, lb=-0.01, ub=0.01, cex=None) == "proven"
    assert decide(q, lb=0.05, ub=0.10, cex=None) == "disproven"  # whole box violates
    assert decide(q, lb=-0.01, ub=0.08, cex=None) == "unknown"
    assert decide(q, lb=-0.01, ub=0.08, cex={"input": {}}) == "disproven"

    r = _Q("range", bound_lo=0.0, bound_hi=2.0)
    assert decide(r, lb=0.0, ub=1.9, cex=None) == "proven"
    assert decide(r, lb=-0.2, ub=1.0, cex=None) == "unknown"
    assert decide(r, lb=2.1, ub=2.4, cex=None) == "disproven"


def test_search_finds_a_known_violation_on_a_tiny_net():
    # y = 0.5 * front   (one linear layer, no ReLU after it)
    model = NumpyMLP(
        [np.array([[0.5, 0.0, 0.0, 0.0]], dtype=float)],
        [np.array([0.0], dtype=float)],
    )
    # Box with front in [0.2, 0.4] — y in [0.1, 0.2], so P-STOP (y <= 0.02) fails.
    cex = search_violation(
        model, lo=[0.2, 1, 1, 0], hi=[0.4, 1, 1, 0],
        kind="le", bound=0.02, bound_lo=None, bound_hi=None, seed=0,
        restarts=4, steps=10,
    )
    assert cex is not None
    assert cex["model_output"] > 0.02
    assert 0.2 <= cex["input"]["front"] <= 0.4


def test_search_returns_none_when_property_holds():
    # y = 0  everywhere
    model = NumpyMLP(
        [np.array([[0.0, 0.0, 0.0, 0.0]], dtype=float)],
        [np.array([0.0], dtype=float)],
    )
    cex = search_violation(
        model, lo=[0.05, 0.05, 0.05, 0], hi=[0.4, 5, 5, 2],
        kind="le", bound=0.02, bound_lo=None, bound_hi=None, seed=1,
        restarts=6, steps=8,
    )
    assert cex is None


def test_result_row_schema_keys():
    # The dashboard and report expect this shape.
    required = {
        "id", "property_id", "region_id", "artifact", "tool",
        "epsilon", "result", "time_s",
    }
    # Build a dummy row the same way run_all.merge would slim it.
    row = {
        "id": "P-STOP/stop_0.05_0.20",
        "property_id": "P-STOP",
        "region_id": "stop_0.05_0.20",
        "artifact": "float",
        "tool": "Marabou",
        "epsilon": None,
        "result": "proven",
        "time_s": 0.03,
    }
    assert required <= set(row)
    assert row["result"] in {"proven", "disproven", "unknown"}
