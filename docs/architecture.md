# Architecture

Edgeproof Bounds · CoreEmpiric. Small models. Proven limits.

## What it is

A small neural speed controller for a synthetic range-sensor platform (front, left, and right ranges, plus current speed). The network proposes a speed command. A deterministic safety gate always checks that proposal and issues the command that is actually used.

The same view-only dashboard is served over Ethernet from a NUCLEO-H723ZG running Zephyr RTOS 4.5, and from a PC simulator when the board is not attached.

## Data flow

```
range sensors + speed
        │
        ▼
  controller (MLP)
        │  proposal
        ▼
  safety gate (rules)
        │  gated command
        ▼
  actuator (simulated)
```

The gate, not the proof, is the safety layer that runs in the loop. Proofs describe the *model* on a stated property and a stated input region, for a named artifact.

## Controller

- Inputs (physical units): front, left, right range (m) and current speed (m/s).
- Output: speed command (m/s).
- Model: a ReLU MLP, width 4 → 16 → 16 → 1, trained on a synthetic teacher.
- The teacher is intentionally more aggressive than the gate near the stop threshold, so the model may propose a non-zero command when front range is still below 0.50 m. That is the case the gate is there to catch, and the case the verifier is there to find.

## Safety gate

Memoryless rules, in this order:

1. Hard stop: if front range < 0.50 m, command = 0.
2. Clearance cap: command ≤ sqrt(2 × 1.50 m/s² × (front − 0.50 m)).
3. Side cap: linear in min(left, right), reaching 2.00 m/s at 0.40 m.
4. Output clip to [0, 2.00] m/s.

Constants live in `common/config.py` and `src/gate_const.h`.

## Artifacts

| Tag | What it is | What a proof of it covers |
|---|---|---|
| `float` | float PyTorch / float ONNX | That float graph |
| `int8_dequant` | same graph with per-tensor int8 weights dequantized back to float | The dequantized float ONNX, **not** TFLite Micro integer kernels |
| `prune50` | 50% unstructured magnitude prune of hidden weights, then fine-tune | The pruned float ONNX |
| `prune80` | 80% prune + fine-tune | The pruned float ONNX |
| `float_int8.tflite` | post-training int8 TFLite used on the board and as a runtime check | **Not proved** in this repo |

## Firmware and simulator

- Board: NUCLEO-H723ZG (STM32H723ZG).
- OS: Zephyr RTOS 4.5.
- Runtime: TensorFlow Lite Micro, int8 model, plus the same gate in C.
- The board serves the dashboard and JSON API over Ethernet (default IPv4 192.0.2.1:80, change in `prj.conf`).
- The PC simulator (`sim/server.py`) serves the same UI and API. Labelled as a PC simulator, not a board run.
- `/api/replay` is implemented on both. A measured on-target replay is still pending a board run.

## Repo layout

```
CMakeLists.txt, prj.conf, linker/, generated/   Zephyr application
src/        firmware sources
common/     shared constants, gate, generator, numpy model
model/      training, export, artifacts
verify/     properties, α-CROWN, Marabou, results
sim/        PC simulator and the web UI
docs/       architecture, properties, method, flashing, results, report, media
scripts/    optional build helper, report, demo recording
tests/      pytest for the generator, gate, and harness
```
