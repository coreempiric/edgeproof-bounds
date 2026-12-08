# Edgeproof Bounds

Small models. Proven limits.

**Hardware:** NUCLEO-H723ZG (STM32H723ZG)  
**OS:** Zephyr RTOS 4.5  
**Runtime:** TensorFlow Lite Micro (int8 on the board), plus a PC simulator with the same UI.

## Demo (PC simulator)

<video controls width="100%" poster="docs/media/dashboard.png">
  <source src="docs/media/demo.mp4" type="video/mp4">
</video>

*PC simulator — not a board recording.* [GIF version](docs/media/demo.gif)

![PC simulator demo](docs/media/demo.gif)

The clip shows a range scenario playing, the model proposal versus the gate, the verification table, and a counterexample replay where the gate catches a stop-region proposal.

## What this project does

- A small neural speed / stop controller, wrapped in a rule-based safety gate that always checks the model's proposal.
- α-CROWN and Marabou check stated properties over stated input regions, for the float, int8-dequantised, and pruned versions of the same model.
- Every query is reported honestly as proven, disproven with a counterexample, or unknown / timeout.
- A counterexample replay shows the gate catching a stop-region proposal the model alone would let through.
- Runs on the NUCLEO-H723ZG under Zephyr RTOS 4.5, with a view-only web UI over Ethernet, or on the PC simulator with the same UI.

One of two Edgeproof demos by CoreEmpiric. The sibling is [Edgeproof Fit](../edgeproof-fit).

Proofs describe the *model*, on a stated property and a stated input region, for a named artifact. They are not a whole-system guarantee. The gate is the runtime safety layer. Data is synthetic, with fixed seeds.

## Build and flash

From a Zephyr 4.5 west workspace, with `tflite-micro` enabled once (see [`docs/flashing.md`](docs/flashing.md)):

```bash
cd edgeproof-bounds
rm -rf build && west build -b nucleo_h723zg .
west flash -r openocd
```

If the board refuses to halt:

```bash
west flash -r openocd --cmd-pre-init 'reset_config srst_only srst_nogate connect_assert_srst'
```

The default image uses the internal 64 MHz HSI and a 400 MHz PLL (SYSCLK 400 MHz, HCLK 200 MHz, APB 100 MHz), set in `boards/nucleo_h723zg.overlay`. The stock board clock (ST-LINK 8 MHz HSE bypass, 550 MHz PLL) panicked during early clock setup on a NUCLEO-H723ZG before UART was up.

You can also copy `build/zephyr/zephyr.bin` onto the `NOD_H723ZG` drive. Default IPv4 is `192.0.2.1/24` (set in `prj.conf`). On a direct cable, set the PC to `192.0.2.3/24` with no gateway. Full notes, including a blank-console / no-ping checklist: [`docs/flashing.md`](docs/flashing.md).

## Key results

192 queries, 4 artifacts (float, int8-dequantized ONNX, 50% prune, 80% prune), two tools (α-CROWN / auto_LiRPA 0.8.0 and Marabou).

| | Proven | Disproven | Unknown / timeout |
|---|---:|---:|---:|
| All | 79 | 100 | 13 |
| α-CROWN | 38 | 47 | 11 |
| Marabou | 41 | 53 | 2 |

**P-STOP, full operating box on the side inputs and speed.** “If front range < 0.50 m then model speed command ≤ 0.02 m/s.”

| Front band | float, α-CROWN | float, Marabou | prune 80%, both tools |
|---|---|---|---|
| [0.05, 0.20] m | unknown (loose bound) | **proven** (0.030 s) | proven |
| [0.20, 0.30] m | unknown | disproven | **proven** |
| [0.30, 0.50) m | disproven | disproven | disproven |

Marabou completes the near-band proof that α-CROWN left open. 80% pruning *widens* the proven stop band to 0.30 m (the near-region output collapses). The int8-dequantized graph keeps the same band margin as float in this run. The int8-dequant proofs cover a float graph with dequantized int8 weights, not TFLite Micro integer kernels.

A float counterexample at front = 0.36 m gives model y = 0.029 m/s. The gate still forces 0. The dashboard replays that point.

**Firmware, NUCLEO-H723ZG, Zephyr RTOS 4.5** (measured from the image, not from a running board): FLASH 227916 B of 1 MB (21.74%); RAM 151820 B of 320 KB (46.33%), plus 16 KB Ethernet DMA in SRAM2. No on-target latency or energy numbers. See [`docs/results.md`](docs/results.md) for the current image.

Full tables, property text, and limitations: [`docs/results.md`](docs/results.md), [`docs/verification_report.pdf`](docs/verification_report.pdf), [`docs/limitations.md`](docs/limitations.md).

## Quick start

### PC simulator

```bash
python sim/server.py          # http://127.0.0.1:8080
# optional port:  python sim/server.py 8081
```

Open the URL. The page is view-only: pick a scenario and an artifact, read the verification table, replay a listed counterexample. The badge says “PC simulator”.

### native_sim (no board)

Same application logic in a host process (not a model of the STM32H7). HTTP on `127.0.0.1:18080`. On a 64-bit host without 32-bit `gcc-multilib`, use the 64-bit variant:

```bash
cd edgeproof-bounds
rm -rf build-native && west build -b native_sim/native/64 . -d build-native
./scripts/run_native_sim.sh
```

(The default `rm -rf build-native && west build -b native_sim . -d build-native` needs a 32-bit host toolchain.)

LD1 (green, `led0`) blinks twice when `main` starts, then stays on once the network interface is up. This firmware does not drive LD3 (red). On-target counterexample replay is implemented and still pending a lab board run.

### Tests and verification

```bash
python -m pytest tests
# Reproduce the verification table (Marabou may need its own interpreter):
python verify/run_all.py --skip-train
```

Step-by-step tool commands: [`docs/verification_method.md`](docs/verification_method.md).

## Layout

```
CMakeLists.txt, prj.conf, linker/, boards/, generated/
            out-of-tree Zephyr 4.5 application (NUCLEO-H723ZG; native_sim overlay)
src/        firmware sources (main.c, gate, HTTP, TFLite Micro runner)
common/     constants, safety gate, synthetic generator, numpy model
model/      training, prune, int8-dequant, ONNX / TFLite export, artifacts/
verify/     property specs, α-CROWN, Marabou, merged results
sim/        PC simulator and the dashboard (sim/static)
docs/       architecture, properties, method, flashing, results, report, media
scripts/    optional build helper, report PDF, demo recording
tests/      generator, gate, verification harness
```

## Method, in brief

- **P-STOP** — if front < 0.50 m then y ≤ 0.02 m/s, on a stated box.
- **P-RANGE** — 0 ≤ y ≤ 2.00 m/s, on a stated box.
- **P-MONO** — increasing only the front range by at least 0.05 m never lowers y, on a stated box.

α-CROWN gives incomplete bounds on the PyTorch module. Marabou decides SAT/UNSAT on the exported ONNX. A concrete counterexample (local search, including box corners) always wins over a solver UNSAT. Outcomes are proven, disproven, or unknown/timeout.

## Limitations

Proofs are not a whole-system guarantee and are not a claim that the product is “safe”. The `int8_dequant` proofs do not cover TFLite Micro integer kernels. Marabou can return unsound UNSAT on some box queries for this graph; those rows are recorded as disproven when a concrete evaluation violates the property. No certification, conformity, or compliance claim is made. Details in [`docs/limitations.md`](docs/limitations.md).

## Licence

Source in this repository is Apache-2.0. See [LICENSE](LICENSE).
