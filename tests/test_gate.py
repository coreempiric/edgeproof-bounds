"""Tests for the deterministic safety gate."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import config as C
from common.gate import apply_gate, clearance_cap, side_cap, teacher_speed


def test_hard_stop_below_threshold():
    r = apply_gate(front=0.49, left=2.0, right=2.0, speed=1.5, proposal=1.4)
    assert r.hard_stop
    assert r.gated == pytest.approx(0.0)
    assert "hard stop" in r.reason


def test_hard_stop_ignores_a_large_proposal():
    r = apply_gate(front=0.10, left=0.10, right=0.10, speed=2.0, proposal=2.0)
    assert r.gated == 0.0


def test_open_corridor_accepts_a_reasonable_proposal():
    r = apply_gate(front=4.0, left=2.0, right=2.0, speed=1.2, proposal=1.2)
    assert not r.hard_stop
    assert r.gated == pytest.approx(1.2)
    assert r.reason == "proposal accepted"


def test_clearance_cap_clips_an_aggressive_proposal():
    front = 0.70  # 0.20 m of slack at 1.5 m/s^2 -> v_cap = sqrt(0.6) ≈ 0.775
    cap = clearance_cap(front)
    assert cap == pytest.approx(math.sqrt(2 * C.GATE_DECEL * 0.20))
    r = apply_gate(front, 3.0, 3.0, 1.5, proposal=1.8)
    assert r.gated == pytest.approx(cap)
    assert "clearance cap" in r.reason


def test_side_cap_clips_when_sides_are_tight():
    r = apply_gate(front=4.0, left=0.10, right=2.0, speed=1.0, proposal=1.8)
    expected = C.V_MAX * (0.10 / C.GATE_SIDE_FULL)
    assert r.gated == pytest.approx(expected)
    assert "side cap" in r.reason


def test_gate_never_exceeds_v_max_or_goes_negative():
    rng = np.random.default_rng(0)
    for _ in range(500):
        front, left, right, speed = rng.uniform(
            [C.FRONT_MIN, C.LEFT_MIN, C.RIGHT_MIN, C.SPEED_MIN],
            [C.FRONT_MAX, C.LEFT_MAX, C.RIGHT_MAX, C.SPEED_MAX],
        )
        proposal = float(rng.uniform(-1.0, 5.0))
        r = apply_gate(front, left, right, speed, proposal)
        assert 0.0 <= r.gated <= C.V_MAX + 1e-12
        if front < C.GATE_STOP_RANGE:
            assert r.gated == 0.0


def test_teacher_is_more_aggressive_than_the_gate_near_the_boundary():
    # In the band between the teacher stop and the gate stop, the teacher
    # may command motion; the gate must still force a stop.
    front = 0.45
    proposal = teacher_speed(front, 2.0, 2.0, 1.2)
    assert proposal > 0.0
    r = apply_gate(front, 2.0, 2.0, 1.2, proposal)
    assert r.gated == 0.0
