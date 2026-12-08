"""Tests for the synthetic range-sensor generator."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import config as C
from common.generate import (
    labelled_dataset, random_operating_box, scenario_step, scenario_trace,
    SCENARIO_IDS,
)


def test_operating_box_respects_bounds():
    rng = np.random.default_rng(0)
    front, left, right, speed = random_operating_box(2000, rng)
    assert front.min() >= C.FRONT_MIN - 1e-9
    assert front.max() <= C.FRONT_MAX + 1e-9
    assert left.min() >= C.LEFT_MIN - 1e-9
    assert right.max() <= C.RIGHT_MAX + 1e-9
    assert speed.min() >= C.SPEED_MIN - 1e-9
    assert speed.max() <= C.SPEED_MAX + 1e-9


def test_labelled_dataset_is_deterministic():
    a = labelled_dataset(200, seed=123)
    b = labelled_dataset(200, seed=123)
    c = labelled_dataset(200, seed=124)
    assert np.allclose(a["x"], b["x"])
    assert np.allclose(a["y"], b["y"])
    assert not np.allclose(a["x"], c["x"])
    assert a["y"].min() >= -1e-6
    assert a["y"].max() <= C.V_MAX + 1e-6


def test_labelled_dataset_oversamples_stop_region():
    data = labelled_dataset(4000, seed=7, noise_std=0.0, creep_frac=0.0)
    frac = float(np.mean(data["front"] < C.P_STOP_FRONT))
    # 35% near-stop by construction, plus no creep in this call.
    assert 0.25 < frac < 0.45


def test_every_scenario_stays_in_the_box():
    for name in SCENARIO_IDS:
        trace = scenario_trace(name, duration_s=24.0, dt=0.1, seed=99)
        assert len(trace) == 240
        for row in trace:
            assert C.FRONT_MIN <= row["front"] <= C.FRONT_MAX
            assert C.LEFT_MIN <= row["left"] <= C.LEFT_MAX
            assert C.RIGHT_MIN <= row["right"] <= C.RIGHT_MAX
            assert C.SPEED_MIN <= row["speed"] <= C.SPEED_MAX


def test_closing_gap_crosses_the_stop_threshold():
    fronts = [row["front"] for row in scenario_trace("closing_gap", seed=1)]
    assert max(fronts) > C.P_STOP_FRONT
    assert min(fronts) < C.P_STOP_FRONT


def test_scenario_step_rejects_unknown_names():
    with pytest.raises(ValueError):
        scenario_step("not_a_scenario", 0.0)
