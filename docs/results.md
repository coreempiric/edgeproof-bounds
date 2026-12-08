# Results

Edgeproof Bounds · CoreEmpiric. Small models. Proven limits.

Figures below come from the run stored in `verify/results/results.json`. Re-run `verify/run_all.py` to refresh them.

## Overall

192 queries (4 artifacts × 24 properties-and-regions × 2 tools):

| | Proven | Disproven | Unknown / timeout | Total |
|---|---:|---:|---:|---:|
| All | 79 | 100 | 13 | 192 |
| α-CROWN (auto_LiRPA 0.8.0, CROWN-Optimized) | 38 | 47 | 11 | 96 |
| Marabou (maraboupy, 20 s timeout, concrete cross-check) | 41 | 53 | 2 | 96 |

By artifact (both tools):

| Artifact | Proven | Disproven | Unknown | Total |
|---|---:|---:|---:|---:|
| float | 19 | 27 | 2 | 48 |
| int8-dequantized ONNX | 19 | 24 | 5 | 48 |
| prune 50% | 19 | 24 | 5 | 48 |
| prune 80% | 22 | 25 | 1 | 48 |

Proofs cover the named artifact only. `int8_dequant` is a float graph with dequantized int8 weights, not the TFLite Micro integer kernels.

## P-STOP bands (front range below 0.50 m, other inputs in the operating box)

This is the verified-margin picture.

| Front band (m) | float, α-CROWN | float, Marabou | int8-dequant, Marabou | prune 50%, Marabou | prune 80%, both tools |
|---|---|---|---|---|---|
| [0.05, 0.20] | unknown (loose bound) | proven (0.030 s) | proven | proven | proven |
| [0.20, 0.30] | unknown | disproven | disproven | disproven | proven |
| [0.30, 0.38] | disproven | disproven | disproven | disproven | disproven |
| [0.38, 0.45] | disproven | disproven | disproven | disproven | disproven |
| [0.45, 0.50) | disproven | disproven | disproven | disproven | disproven |

Marabou completes the float proof on [0.05, 0.20] m that α-CROWN left unknown. After 80% magnitude prune and fine-tune, the near-region output collapses and **both** tools prove [0.05, 0.30] m. The int8-dequantized graph keeps the same band margin as float in this run (proven only to 0.20 m). Pruning moved the verified margin; quantization did not, on these bands.

A concrete float counterexample used in the dashboard replay: front = 0.36 m, left = 3.76 m, right = 1.29 m, speed = 1.50 m/s, model y = 0.029 m/s (above the 0.02 m/s stop threshold). The gate still forces 0 because front < 0.50 m.

## P-STOP ε-balls

Around the near and mid centres, all four artifacts are proven at ε ∈ {0.02, 0.05, 0.10} m. Around the side and edge centres (front ≈ 0.35 m and 0.42 m) all four are disproven at every listed ε. Counts per artifact, both tools, all three radii: 4 proven and 4 disproven per ε (8 queries).

## P-RANGE and P-MONO

- Mid-box ε-balls for P-RANGE (output in [0, 2.00] m/s) are proven for every artifact by both tools.
- The full operating box is **not** proved for the float model: a concrete point at tight sides (left = right = 0.05 m, front ≈ 3.50 m) yields y ≈ −0.15 m/s. The gate floors this to 0. Marabou returned UNSAT on that box; the concrete evaluation overrides it (`+pre_search`). See `docs/limitations.md`.
- P-MONO is disproven on the listed boxes for the float and prune-80 artifacts. Marabou timed out (unknown) on the far box for int8-dequant and prune 50%.

## Firmware image (NUCLEO-H723ZG, Zephyr RTOS 4.5)

From the Zephyr memory report of a successful `west build -b nucleo_h723zg .`: The default image uses the internal 64 MHz HSI and a 400 MHz PLL (SYSCLK 400 MHz, HCLK 200 MHz, APB 100 MHz), not the stock board 550 MHz clock.

| Region | Used | Size | Used fraction |
|---|---:|---:|---:|
| FLASH | 227916 B | 1 MB | 21.74% |
| RAM | 151820 B | 320 KB | 46.33% |
| SRAM2 (`eth_stm32` DMA) | 16 KB | 16 KB | 100% |

The 32 KB TFLite tensor arena sits in AXI SRAM (`zephyr,sram` at 0x24000000), not in DTCM. Ethernet DMA descriptors and buffers are in SRAM2 at 0x30004000 (the STM32H7 Ethernet DMA cannot use DTCM; the Zephyr STM32H7 MPU already marks this region uncached). The int8 TFLite model is 3504 bytes. No on-target latency or energy figure is reported; those need a board measurement.

The present default is a few hundred FLASH bytes larger than a stock-clock image because `boards/nucleo_h723zg.overlay` ships the internal 400 MHz clock in the DTB. The earlier FLASH/RAM increase versus pre-diagnostic images came from diagnostic options (`CONFIG_ASSERT`, immediate logging, `CONFIG_INIT_STACKS`), a 32 KB system heap, and alignment with the Zephyr `http_server` / `zperf` network Kconfig used in CI on this board.

On-target counterexample replay is implemented (`POST /api/replay`) and is pending a lab board run.
