"""Physical units and operating-box constants for the speed-gate controller.

All lengths are metres, all speeds are metres per second.
"""

# Operating box (inclusive), used as the default verification domain.
FRONT_MIN = 0.05
FRONT_MAX = 5.00
LEFT_MIN = 0.05
LEFT_MAX = 5.00
RIGHT_MIN = 0.05
RIGHT_MAX = 5.00
SPEED_MIN = 0.00
SPEED_MAX = 2.00

V_MAX = 2.00

# Deterministic safety gate.
GATE_STOP_RANGE = 0.50          # hard stop if front range is below this
GATE_STOP_OUTPUT = 0.00         # commanded speed on a hard stop
GATE_DECEL = 1.50               # m/s^2 used for the clearance speed cap
GATE_SIDE_FULL = 0.40           # side range at which the side cap reaches V_MAX

# Property P-STOP: "stop" means the model speed command is at or below this.
# A small positive threshold is used so a true zero is not lost to rounding.
P_STOP_FRONT = GATE_STOP_RANGE
P_STOP_SPEED = 0.02

# Teacher used only to label synthetic training data. It is intentionally
# more aggressive than the gate (stops later, higher assumed deceleration)
# so the trained model may propose a non-zero command inside the gate's
# stop region. The gate, not the model, is the safety layer.
TEACHER_STOP_RANGE = 0.40
TEACHER_DECEL = 2.00
TEACHER_SIDE_FULL = 0.30
TEACHER_CRUISE = 1.40

# Input and output scales for a physical-unit network:
#   x_phys / INPUT_SCALE  ->  network  ->  y_norm * V_MAX
INPUT_SCALE = (FRONT_MAX, LEFT_MAX, RIGHT_MAX, SPEED_MAX)  # (5, 5, 5, 2)
OUTPUT_SCALE = V_MAX

# Network width. Kept small so CROWN and Marabou stay tractable on CPU.
HIDDEN = (16, 16)

# Reproducible generator seeds.
SEED_TRAIN = 20261201
SEED_CALIB = 20261202
SEED_SCENARIO = 20261203
SEED_PRUNE = 20261204

# Artifact identifiers used everywhere (filenames, tables, firmware labels).
ARTIFACTS = (
    "float",
    "int8_dequant",
    "prune50",
    "prune80",
)

ARTIFACT_LABELS = {
    "float": "float ONNX / float PyTorch",
    "int8_dequant": "int8-dequantized ONNX (float graph, int8 weights dequantized)",
    "prune50": "float ONNX, 50% magnitude prune + fine-tune",
    "prune80": "float ONNX, 80% magnitude prune + fine-tune",
}

# What each proof actually covers. int8 TFLite Micro integer kernels are
# not claimed here.
ARTIFACT_PROOF_COVERS = {
    "float": "float PyTorch module and the exported float ONNX graph",
    "int8_dequant": (
        "ONNX graph with dequantized int8 weights (float arithmetic). "
        "Does not cover TFLite Micro integer kernels or rounding in the "
        "on-target runtime."
    ),
    "prune50": "pruned-and-fine-tuned float PyTorch module and its float ONNX graph",
    "prune80": "pruned-and-fine-tuned float PyTorch module and its float ONNX graph",
}
