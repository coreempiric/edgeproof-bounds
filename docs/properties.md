# Properties

Edgeproof Bounds · CoreEmpiric. Small models. Proven limits.

Each property is stated in words and as math. A query is always a property plus a closed axis-aligned input box in physical units. “Proven” means the named artifact satisfies that property on that box, according to the named tool, subject to the limitations in `docs/limitations.md`.

The safety gate is not part of these properties. They describe the model alone.

## P-STOP — Obstacle stop

**Words.** If the front range is below 0.50 m, the model speed command is at most 0.02 m/s, for every input in the stated box.

**Math.** ∀x ∈ B: (x_front < 0.50) ⇒ (y(x) ≤ 0.02)

Every P-STOP query in this repo already restricts B so that x_front ∈ [lo, hi] with hi ≤ 0.50, so the query reduces to y(x) ≤ 0.02 on that box.

**Regions.**

- Bands, with left, right, and speed in the full operating box:
  [0.05, 0.20], [0.20, 0.30], [0.30, 0.38], [0.38, 0.45], [0.45, 0.499] m.
- ε-balls of radius 0.02, 0.05, and 0.10 around four centres, clipped so front stays ≤ 0.499 m.

The 0.02 m/s threshold is a small positive “stop” allowance, stated here so a true zero is not lost to rounding. It is not a claim about vehicle braking performance.

## P-RANGE — Output range

**Words.** The model speed command stays inside [0, 2.00] m/s for every input in the stated box.

**Math.** ∀x ∈ B: 0 ≤ y(x) ≤ 2.00

**Regions.** The full operating box, and ε-balls of radius 0.02, 0.05, and 0.10 around a mid-box centre (2.00, 1.50, 1.50, 1.00).

## P-MONO — Front-range monotonicity

**Words.** Increasing only the front range by at least 0.05 m never lowers the model speed command, for every input in the stated box.

**Math.** ∀x ∈ B, ∀δ ∈ [δ_lo, δ_hi]: y(x_front+δ, x_left, x_right, x_speed) − y(x) ≥ 0

**Regions.** Three boxes (near / mid / far front range) with δ in a positive interval. The monotonicity network is a 5-input difference graph built from Linear and ReLU only, so Marabou can parse it.

## Operating box

| Input | Min | Max | Unit |
|---|---:|---:|---|
| Front range | 0.05 | 5.00 | m |
| Left range | 0.05 | 5.00 | m |
| Right range | 0.05 | 5.00 | m |
| Speed | 0.00 | 2.00 | m/s |
