#!/usr/bin/env python3
"""Export float / pruned / int8-dequant artifacts to ONNX and TFLite.

ONNX graphs are what Marabou and (optionally) CROWN load. TFLite files are
what the firmware and the PC simulator's int8 path use.

The int8 TFLite file is a separate artifact from int8_dequant ONNX. Proofs
run on the ONNX dequantized graph do not cover the TFLite integer kernels.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import config as C  # noqa: E402
from common.generate import labelled_dataset  # noqa: E402
from common.network import NumpyMLP  # noqa: E402
from model.train import SpeedNet, load_numpy_into_torch  # noqa: E402

ART = ROOT / "model" / "artifacts"
TAGS = ("float", "int8_dequant", "prune50", "prune80")


class MonoNet(nn.Module):
    """y(front+δ, …) − y(front, …), 5-D input, Linear+ReLU only (no Slice).

    Both branches take [front, left, right, speed, delta]. Branch A ignores
    delta (those first-layer weights are zero). Branch B adds W[:,0]*delta,
    which is equivalent to evaluating the original net at front+delta.
    """

    def __init__(self, net: SpeedNet):
        super().__init__()
        linears = [m for m in net.net if isinstance(m, nn.Linear)]
        w0 = linears[0].weight.detach()
        b0 = linears[0].bias.detach()
        h0 = w0.shape[0]

        def first_layer(on_delta: bool) -> nn.Linear:
            layer = nn.Linear(5, h0)
            with torch.no_grad():
                layer.weight[:, :4].copy_(w0)
                if on_delta:
                    layer.weight[:, 4].copy_(w0[:, 0])
                else:
                    layer.weight[:, 4].zero_()
                layer.bias.copy_(b0)
            return layer

        def tail() -> nn.Sequential:
            parts: list[nn.Module] = []
            for src in linears[1:]:
                dst = nn.Linear(src.in_features, src.out_features)
                with torch.no_grad():
                    dst.weight.copy_(src.weight.detach())
                    dst.bias.copy_(src.bias.detach())
                parts.append(dst)
            # Interleave ReLU on all but the last Linear.
            seq: list[nn.Module] = []
            # first-layer ReLU is applied in forward before the tail
            for i, lin in enumerate(parts):
                seq.append(lin)
                if i < len(parts) - 1:
                    seq.append(nn.ReLU())
            return nn.Sequential(*seq)

        self.a1 = first_layer(False)
        self.b1 = first_layer(True)
        self.a_tail = tail()
        self.b_tail = tail()
        # Marabou's ONNX parser accepts Add(var, var) but not Sub(var, var).
        # Negate branch A with a 1x1 Linear so the graph stays Gemm/Relu/Add.
        self.neg = nn.Linear(1, 1, bias=False)
        with torch.no_grad():
            self.neg.weight.fill_(-1.0)

    def forward(self, z):
        a = torch.relu(self.a1(z))
        b = torch.relu(self.b1(z))
        return self.b_tail(b) + self.neg(self.a_tail(a))


def export_onnx(model: nn.Module, path: Path, dim: int = 4,
                input_names=("sensors",), output_names=("speed_cmd",)) -> None:
    model.eval()
    dummy = torch.zeros(1, dim, dtype=torch.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        model, dummy, str(path),
        input_names=list(input_names),
        output_names=list(output_names),
        opset_version=12,
        dynamo=False,
        do_constant_folding=True,
    )


def keras_from_numpy(np_model: NumpyMLP):
    import tensorflow as tf

    inp = tf.keras.Input(shape=(4,), name="sensors", dtype="float32")
    h = inp
    for i, (w, b) in enumerate(zip(np_model.weights, np_model.biases)):
        last = i == len(np_model.weights) - 1
        units = w.shape[0]
        layer = tf.keras.layers.Dense(
            units, activation=None if last else "relu", name=f"dense_{i}"
        )
        h = layer(h)
        layer.set_weights([w.T.astype(np.float32), b.astype(np.float32)])
    return tf.keras.Model(inp, h, name="speed_net")


def export_tflite_float(np_model: NumpyMLP, path: Path) -> None:
    import tensorflow as tf

    km = keras_from_numpy(np_model)
    converter = tf.lite.TFLiteConverter.from_keras_model(km)
    converter.optimizations = []
    data = converter.convert()
    path.write_bytes(data)


def export_tflite_int8(np_model: NumpyMLP, path: Path, seed: int) -> None:
    """Full-integer int8 TFLite from the given weights, with a calibration set.

    This file is the on-target / simulator int8 runtime artifact. It is not
    the artifact the CROWN and Marabou proofs in this repo cover.
    """
    import tensorflow as tf

    km = keras_from_numpy(np_model)
    cal = labelled_dataset(400, seed=seed, noise_std=0.0, creep_frac=0.0)

    def gen():
        for row in cal["x"]:
            yield [row.reshape(1, 4)]

    converter = tf.lite.TFLiteConverter.from_keras_model(km)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = gen
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    data = converter.convert()
    path.write_bytes(data)


def tflite_to_c_array(tflite_path: Path, c_path: Path, symbol: str) -> None:
    data = tflite_path.read_bytes()
    lines = [
        "/* Auto-generated from {} — do not edit. */".format(tflite_path.name),
        "#include <stdint.h>",
        f"const unsigned char {symbol}[] = {{",
    ]
    chunk = 12
    for i in range(0, len(data), chunk):
        part = ", ".join(f"0x{b:02x}" for b in data[i:i + chunk])
        lines.append("    " + part + ",")
    lines.append("};")
    lines.append(f"const unsigned int {symbol}_len = {len(data)};")
    c_path.parent.mkdir(parents=True, exist_ok=True)
    c_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ART.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for tag in TAGS:
        np_model = NumpyMLP.from_json(ART / f"{tag}.json")
        tm = load_numpy_into_torch(np_model, SpeedNet())
        onnx_path = ART / f"{tag}.onnx"
        export_onnx(tm, onnx_path, dim=4)
        mono_path = ART / f"{tag}_mono.onnx"
        export_onnx(MonoNet(tm), mono_path, dim=5,
                    input_names=("sensors_and_delta",), output_names=("speed_delta",))
        sizes[tag] = {"onnx_bytes": onnx_path.stat().st_size,
                      "mono_onnx_bytes": mono_path.stat().st_size}

        tfl_f = ART / f"{tag}_float.tflite"
        export_tflite_float(np_model, tfl_f)
        sizes[tag]["tflite_float_bytes"] = tfl_f.stat().st_size

    # On-target model: int8 TFLite built from the *float* weights (PTQ).
    float_np = NumpyMLP.from_json(ART / "float.json")
    tfl_i = ART / "float_int8.tflite"
    export_tflite_int8(float_np, tfl_i, seed=C.SEED_CALIB)
    sizes["float_int8_tflite_bytes"] = tfl_i.stat().st_size
    tflite_to_c_array(
        tfl_i,
        ROOT / "src" / "model_data.c",
        "g_speed_model",
    )
    # Also ship a header with the length symbol.
    header = ROOT / "src" / "model_data.h"
    header.write_text(
        "#pragma once\n"
        "#include <cstdint>\n"
        "#ifdef __cplusplus\nextern \"C\" {\n#endif\n"
        "extern const unsigned char g_speed_model[];\n"
        "extern const unsigned int g_speed_model_len;\n"
        "#ifdef __cplusplus\n}\n#endif\n",
        encoding="utf-8",
    )
    (ART / "export_sizes.json").write_text(json.dumps(sizes, indent=2), encoding="utf-8")
    print("exported", json.dumps(sizes, indent=2))


if __name__ == "__main__":
    main()
