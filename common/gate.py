"""Deterministic safety gate that always has the last word on the speed command.

The model proposes a speed. This module checks the proposal against a hard
stop, a stopping-distance cap, a side-clearance cap, and [0, V_MAX].
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Iterable

from . import config as C


@dataclass(frozen=True)
class GateResult:
    gated: float
    proposal: float
    reason: str
    hard_stop: bool
    clearance_cap: float
    side_cap: float


def clearance_cap(front: float, stop_range: float = C.GATE_STOP_RANGE,
                  decel: float = C.GATE_DECEL, v_max: float = C.V_MAX) -> float:
    """Maximum speed that can still stop before `stop_range` at `decel`."""
    slack = front - stop_range
    if slack <= 0.0:
        return 0.0
    return min(v_max, sqrt(2.0 * decel * slack))


def side_cap(left: float, right: float, full: float = C.GATE_SIDE_FULL,
             v_max: float = C.V_MAX) -> float:
    """Linear cap from 0 at zero side clearance to v_max at `full` metres."""
    side = min(left, right)
    if side <= 0.0:
        return 0.0
    if side >= full:
        return v_max
    return v_max * (side / full)


def apply_gate(front: float, left: float, right: float, speed: float,
               proposal: float) -> GateResult:
    """Apply the gate to a single model proposal.

    `speed` is accepted for signature stability with the controller input
    vector; the gate itself is memoryless and does not use current speed
    except through the proposal.
    """
    _ = speed
    cap_c = clearance_cap(front)
    cap_s = side_cap(left, right)
    hard = front < C.GATE_STOP_RANGE
    if hard:
        gated = C.GATE_STOP_OUTPUT
        reason = "hard stop: front range below {:.2f} m".format(C.GATE_STOP_RANGE)
    else:
        gated = proposal
        reasons = []
        if gated > cap_c:
            gated = cap_c
            reasons.append("clearance cap")
        if gated > cap_s:
            gated = cap_s
            reasons.append("side cap")
        if gated > C.V_MAX:
            gated = C.V_MAX
            reasons.append("v_max")
        if gated < 0.0:
            gated = 0.0
            reasons.append("floor 0")
        reason = ("proposal accepted" if not reasons
                  else "clipped: " + ", ".join(reasons))
    return GateResult(
        gated=float(gated),
        proposal=float(proposal),
        reason=reason,
        hard_stop=hard,
        clearance_cap=float(cap_c),
        side_cap=float(cap_s),
    )


def apply_gate_batch(front, left, right, speed, proposal) -> list[GateResult]:
    """Vector-friendly wrapper; arguments are equal-length iterables."""
    return [apply_gate(f, l, r, s, p)
            for f, l, r, s, p in zip(front, left, right, speed, proposal)]


def teacher_speed(front: float, left: float, right: float, speed: float) -> float:
    """Labelling function for synthetic training data. Not a safety gate."""
    if front < C.TEACHER_STOP_RANGE:
        return 0.0
    cap_c = clearance_cap(front, stop_range=C.TEACHER_STOP_RANGE,
                          decel=C.TEACHER_DECEL)
    cap_s = side_cap(left, right, full=C.TEACHER_SIDE_FULL)
    cruise = min(speed + 0.30, C.TEACHER_CRUISE, C.V_MAX)
    y = min(cruise, cap_c, cap_s, C.V_MAX)
    return max(0.0, y)
