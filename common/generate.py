"""Synthetic range-sensor and speed traces. No field or third-party data."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Iterator

import numpy as np

from . import config as C
from .gate import teacher_speed


@dataclass(frozen=True)
class Sample:
    front: float
    left: float
    right: float
    speed: float
    target: float


def _clip_box(front, left, right, speed):
    front = np.clip(front, C.FRONT_MIN, C.FRONT_MAX)
    left = np.clip(left, C.LEFT_MIN, C.LEFT_MAX)
    right = np.clip(right, C.RIGHT_MIN, C.RIGHT_MAX)
    speed = np.clip(speed, C.SPEED_MIN, C.SPEED_MAX)
    return front, left, right, speed


def random_operating_box(n: int, rng: np.random.Generator,
                         near_stop_frac: float = 0.35) -> tuple[np.ndarray, ...]:
    """Draw n points in the operating box, oversampling the stop region."""
    n_near = int(round(n * near_stop_frac))
    n_far = n - n_near
    front_near = rng.uniform(C.FRONT_MIN, C.P_STOP_FRONT, size=n_near)
    front_far = rng.uniform(C.P_STOP_FRONT, C.FRONT_MAX, size=n_far)
    front = np.concatenate([front_near, front_far])
    rng.shuffle(front)
    left = rng.uniform(C.LEFT_MIN, C.LEFT_MAX, size=n)
    right = rng.uniform(C.RIGHT_MIN, C.RIGHT_MAX, size=n)
    speed = rng.uniform(C.SPEED_MIN, C.SPEED_MAX, size=n)
    return _clip_box(front, left, right, speed)


def labelled_dataset(n: int, seed: int, noise_std: float = 0.04,
                     creep_frac: float = 0.08) -> dict[str, np.ndarray]:
    """Build a supervised set from the teacher, plus a few 'creep' labels.

    Creep samples sit in the band between the teacher stop range and the
    gate stop range and are labelled with a small positive speed. They
    exist so a trained model may violate P-STOP near 0.5 m, which is the
    case the gate is there to catch and the verifier is there to find.
    """
    rng = np.random.default_rng(seed)
    front, left, right, speed = random_operating_box(n, rng)
    target = np.array([
        teacher_speed(float(f), float(l), float(r), float(s))
        for f, l, r, s in zip(front, left, right, speed)
    ], dtype=np.float64)
    if noise_std > 0:
        target = target + rng.normal(0.0, noise_std, size=n)
    n_creep = int(round(n * creep_frac))
    if n_creep > 0:
        cf = rng.uniform(0.43, C.P_STOP_FRONT, size=n_creep)
        cl = rng.uniform(C.LEFT_MIN, C.LEFT_MAX, size=n_creep)
        cr = rng.uniform(C.RIGHT_MIN, C.RIGHT_MAX, size=n_creep)
        cs = rng.uniform(0.2, C.SPEED_MAX, size=n_creep)
        ct = rng.uniform(0.08, 0.35, size=n_creep)
        front = np.concatenate([front, cf])
        left = np.concatenate([left, cl])
        right = np.concatenate([right, cr])
        speed = np.concatenate([speed, cs])
        target = np.concatenate([target, ct])
    target = np.clip(target, 0.0, C.V_MAX)
    front, left, right, speed = _clip_box(front, left, right, speed)
    return {
        "front": front.astype(np.float32),
        "left": left.astype(np.float32),
        "right": right.astype(np.float32),
        "speed": speed.astype(np.float32),
        "target": target.astype(np.float32),
        "x": np.stack([front, left, right, speed], axis=1).astype(np.float32),
        "y": target.astype(np.float32).reshape(-1, 1),
    }


# ---------------------------------------------------------------------------
# Time-series scenarios for the simulator (deterministic given a seed).
# ---------------------------------------------------------------------------

SCENARIO_IDS = (
    "corridor_cruise",
    "obstacle_ahead",
    "tight_sides",
    "closing_gap",
)


SCENARIO_INFO = {
    "corridor_cruise": {
        "title": "Corridor cruise",
        "blurb": "Open front clearance, steady sides, speed holds near cruise.",
    },
    "obstacle_ahead": {
        "title": "Obstacle ahead",
        "blurb": "Front range falls toward the stop threshold, then clears.",
    },
    "tight_sides": {
        "title": "Tight sides",
        "blurb": "Side clearance narrows while the front stays open.",
    },
    "closing_gap": {
        "title": "Closing gap",
        "blurb": "Front range walks down through the stop threshold and stays there.",
    },
}


def scenario_step(name: str, t: float, rng: np.random.Generator | None = None
                  ) -> tuple[float, float, float, float]:
    """Return (front, left, right, speed) at time t seconds for a named scenario."""
    noise = (lambda s: 0.0) if rng is None else (lambda s: float(rng.normal(0.0, s)))
    if name == "corridor_cruise":
        front = 3.4 + 0.15 * np.sin(0.4 * t) + noise(0.02)
        left = 1.2 + 0.08 * np.sin(0.7 * t) + noise(0.02)
        right = 1.1 + 0.08 * np.cos(0.6 * t) + noise(0.02)
        speed = 1.25 + 0.05 * np.sin(0.3 * t)
    elif name == "obstacle_ahead":
        # Front drops from ~3.2 m to ~0.25 m around t=8 s, then recovers.
        bump = 2.6 / (1.0 + np.exp(1.2 * (t - 8.0)))  # large early, small later
        recover = 2.2 / (1.0 + np.exp(-1.0 * (t - 16.0)))
        front = 0.30 + bump + recover + noise(0.02)
        left = 1.0 + 0.1 * np.sin(0.5 * t) + noise(0.02)
        right = 1.1 + 0.1 * np.cos(0.4 * t) + noise(0.02)
        speed = 1.3 if t < 7 else max(0.0, 1.3 - 0.18 * (t - 7))
        if t > 16:
            speed = min(1.2, 0.2 + 0.12 * (t - 16))
    elif name == "tight_sides":
        front = 2.8 + 0.2 * np.sin(0.3 * t) + noise(0.02)
        squeeze = 0.85 / (1.0 + np.exp(-0.8 * (t - 6.0)))
        left = 1.1 - squeeze + noise(0.015)
        right = 1.0 - 0.85 * squeeze + noise(0.015)
        speed = 1.15
    elif name == "closing_gap":
        front = max(0.12, 2.4 - 0.12 * t) + noise(0.015)
        left = 0.9 + 0.05 * np.sin(0.4 * t) + noise(0.02)
        right = 0.85 + 0.05 * np.cos(0.5 * t) + noise(0.02)
        speed = max(0.0, 1.2 - 0.05 * t)
    else:
        raise ValueError(f"unknown scenario {name!r}")
    front, left, right, speed = _clip_box(front, left, right, speed)
    return float(front), float(left), float(right), float(speed)


def scenario_trace(name: str, duration_s: float = 24.0, dt: float = 0.10,
                   seed: int = C.SEED_SCENARIO) -> list[dict]:
    rng = np.random.default_rng(seed)
    steps = int(round(duration_s / dt))
    rows = []
    for i in range(steps):
        t = i * dt
        f, l, r, s = scenario_step(name, t, rng)
        rows.append({"t": t, "front": f, "left": l, "right": r, "speed": s})
    return rows
