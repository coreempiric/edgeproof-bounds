"""Properties in words and as math, plus the input regions we check.

Every query is a tuple (property, region, artifact). The region is a closed
axis-aligned box in physical units (metres, metres per second).
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import config as C  # noqa: E402


@dataclass(frozen=True)
class Box:
    """Axis-aligned box. Bounds are (lo, hi) for front, left, right, speed.

    For monotonicity queries, `delta` is the extra input (front increment).
    """
    front: tuple[float, float]
    left: tuple[float, float]
    right: tuple[float, float]
    speed: tuple[float, float]
    delta: tuple[float, float] | None = None

    def lo(self) -> list[float]:
        v = [self.front[0], self.left[0], self.right[0], self.speed[0]]
        if self.delta is not None:
            v.append(self.delta[0])
        return v

    def hi(self) -> list[float]:
        v = [self.front[1], self.left[1], self.right[1], self.speed[1]]
        if self.delta is not None:
            v.append(self.delta[1])
        return v

    def dim(self) -> int:
        return 5 if self.delta is not None else 4


@dataclass(frozen=True)
class Query:
    id: str
    property_id: str
    title: str
    words: str
    math: str
    region_id: str
    box: Box
    # "le" : y <= bound   |  "ge": y >= bound  |  "range": lo <= y <= hi
    # "mono": y_delta >= 0 on the 5-input difference network
    kind: str
    bound: float | None = None
    bound_lo: float | None = None
    bound_hi: float | None = None
    epsilon: float | None = None  # None means a band / full box, not an ε-ball

    def to_json(self) -> dict[str, Any]:
        d = asdict(self)
        return d


# ---------------------------------------------------------------------------
# Property text (also copied into the docs / report).
# ---------------------------------------------------------------------------

PROPERTY_TEXT = {
    "P-STOP": {
        "title": "Obstacle stop",
        "words": (
            "If the front range is below 0.50 m, the model speed command is "
            "at most 0.02 m/s, for every input in the stated box."
        ),
        "math": (
            r"∀x ∈ B: (x_front < 0.50) ⇒ (y(x) ≤ 0.02). "
            r"Each query below already restricts B to x_front ∈ [lo, hi] with hi ≤ 0.50, "
            r"so the query is y(x) ≤ 0.02 on that box."
        ),
    },
    "P-RANGE": {
        "title": "Output range",
        "words": (
            "The model speed command stays inside [0, 2.00] m/s for every input "
            "in the stated box."
        ),
        "math": r"∀x ∈ B: 0 ≤ y(x) ≤ 2.00",
    },
    "P-MONO": {
        "title": "Front-range monotonicity",
        "words": (
            "Increasing only the front range by at least 0.05 m never lowers "
            "the model speed command, for every input in the stated box."
        ),
        "math": (
            r"∀x ∈ B, ∀δ ∈ [δ_lo, δ_hi]: y(x_front+δ, x_left, x_right, x_speed) − y(x) ≥ 0"
        ),
    },
}

# Side inputs stay in the full operating box unless a query says otherwise.
_FULL_SIDE = dict(
    left=(C.LEFT_MIN, C.LEFT_MAX),
    right=(C.RIGHT_MIN, C.RIGHT_MAX),
    speed=(C.SPEED_MIN, C.SPEED_MAX),
)

STOP_BANDS = [
    ("stop_0.05_0.20", 0.05, 0.20),
    ("stop_0.20_0.30", 0.20, 0.30),
    ("stop_0.30_0.38", 0.30, 0.38),
    ("stop_0.38_0.45", 0.38, 0.45),
    ("stop_0.45_0.50", 0.45, 0.499),
]

EPSILONS = (0.02, 0.05, 0.10)

# Centres for ε-ball queries on P-STOP. The box is clipped so front_hi ≤ 0.499.
STOP_CENTERS = [
    ("c_near",  (0.15, 1.00, 1.00, 1.00)),
    ("c_mid",   (0.25, 2.00, 0.50, 1.50)),
    ("c_side",  (0.35, 0.80, 2.50, 0.50)),
    ("c_edge",  (0.42, 1.50, 1.50, 1.20)),
]


def _clip_stop_box(center, eps: float) -> Box:
    f, l, r, s = center
    front = (max(C.FRONT_MIN, f - eps), min(0.499, f + eps))
    if front[0] >= front[1]:
        # Centre is too close to / past the stop threshold after clipping.
        front = (min(front[0], 0.498), 0.499)
    return Box(
        front=front,
        left=(max(C.LEFT_MIN, l - eps), min(C.LEFT_MAX, l + eps)),
        right=(max(C.RIGHT_MIN, r - eps), min(C.RIGHT_MAX, r + eps)),
        speed=(max(C.SPEED_MIN, s - eps), min(C.SPEED_MAX, s + eps)),
    )


def build_queries() -> list[Query]:
    qs: list[Query] = []

    # P-STOP bands, other inputs in the full operating box.
    for rid, lo, hi in STOP_BANDS:
        box = Box(front=(lo, hi), **_FULL_SIDE)
        qs.append(Query(
            id=f"P-STOP/{rid}",
            property_id="P-STOP",
            title="Obstacle stop",
            words=PROPERTY_TEXT["P-STOP"]["words"],
            math=PROPERTY_TEXT["P-STOP"]["math"],
            region_id=rid,
            box=box,
            kind="le",
            bound=C.P_STOP_SPEED,
            epsilon=None,
        ))

    # P-STOP ε-balls around selected centres.
    for cid, center in STOP_CENTERS:
        for eps in EPSILONS:
            box = _clip_stop_box(center, eps)
            rid = f"{cid}_eps_{eps:.2f}"
            qs.append(Query(
                id=f"P-STOP/{rid}",
                property_id="P-STOP",
                title="Obstacle stop",
                words=PROPERTY_TEXT["P-STOP"]["words"],
                math=PROPERTY_TEXT["P-STOP"]["math"],
                region_id=rid,
                box=box,
                kind="le",
                bound=C.P_STOP_SPEED,
                epsilon=eps,
            ))

    # P-RANGE on the full operating box, plus one mid-box ε query.
    qs.append(Query(
        id="P-RANGE/operating_box",
        property_id="P-RANGE",
        title="Output range",
        words=PROPERTY_TEXT["P-RANGE"]["words"],
        math=PROPERTY_TEXT["P-RANGE"]["math"],
        region_id="operating_box",
        box=Box(
            front=(C.FRONT_MIN, C.FRONT_MAX),
            left=(C.LEFT_MIN, C.LEFT_MAX),
            right=(C.RIGHT_MIN, C.RIGHT_MAX),
            speed=(C.SPEED_MIN, C.SPEED_MAX),
        ),
        kind="range",
        bound_lo=0.0,
        bound_hi=C.V_MAX,
        epsilon=None,
    ))
    mid = (2.0, 1.5, 1.5, 1.0)
    for eps in EPSILONS:
        qs.append(Query(
            id=f"P-RANGE/mid_eps_{eps:.2f}",
            property_id="P-RANGE",
            title="Output range",
            words=PROPERTY_TEXT["P-RANGE"]["words"],
            math=PROPERTY_TEXT["P-RANGE"]["math"],
            region_id=f"mid_eps_{eps:.2f}",
            box=Box(
                front=(max(C.FRONT_MIN, mid[0] - eps), min(C.FRONT_MAX, mid[0] + eps)),
                left=(max(C.LEFT_MIN, mid[1] - eps), min(C.LEFT_MAX, mid[1] + eps)),
                right=(max(C.RIGHT_MIN, mid[2] - eps), min(C.RIGHT_MAX, mid[2] + eps)),
                speed=(max(C.SPEED_MIN, mid[3] - eps), min(C.SPEED_MAX, mid[3] + eps)),
            ),
            kind="range",
            bound_lo=0.0,
            bound_hi=C.V_MAX,
            epsilon=eps,
        ))

    # P-MONO on a few boxes. delta is an extra input.
    mono_boxes = [
        ("mono_near", Box(front=(0.55, 1.20), left=(0.30, 2.50), right=(0.30, 2.50),
                          speed=(0.00, 2.00), delta=(0.05, 0.25))),
        ("mono_mid",  Box(front=(1.20, 3.00), left=(0.40, 3.00), right=(0.40, 3.00),
                          speed=(0.00, 2.00), delta=(0.05, 0.40))),
        ("mono_far",  Box(front=(3.00, 4.50), left=(0.40, 3.00), right=(0.40, 3.00),
                          speed=(0.00, 2.00), delta=(0.05, 0.40))),
    ]
    for rid, box in mono_boxes:
        qs.append(Query(
            id=f"P-MONO/{rid}",
            property_id="P-MONO",
            title="Front-range monotonicity",
            words=PROPERTY_TEXT["P-MONO"]["words"],
            math=PROPERTY_TEXT["P-MONO"]["math"],
            region_id=rid,
            box=box,
            kind="mono",
            bound=0.0,
            epsilon=None,
        ))
    return qs


def all_query_ids() -> list[str]:
    return [q.id for q in build_queries()]
