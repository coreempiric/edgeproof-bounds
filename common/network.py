"""Small ReLU MLP in physical units, plus prune / int8-dequant helpers.

The stored weights always map physical inputs (m, m, m, m/s) to a physical
speed command (m/s). Training happens in this same space.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import numpy as np

from . import config as C


def relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(x, 0.0)


class NumpyMLP:
    """Minimal inference for a stack of Linear + ReLU, last layer linear."""

    def __init__(self, weights: list[np.ndarray], biases: list[np.ndarray]):
        assert len(weights) == len(biases)
        self.weights = [np.asarray(w, dtype=np.float64) for w in weights]
        self.biases = [np.asarray(b, dtype=np.float64) for b in biases]

    def __call__(self, x: np.ndarray) -> np.ndarray:
        h = np.asarray(x, dtype=np.float64)
        if h.ndim == 1:
            h = h.reshape(1, -1)
        for i, (w, b) in enumerate(zip(self.weights, self.biases)):
            h = h @ w.T + b
            if i < len(self.weights) - 1:
                h = relu(h)
        return h

    def predict_one(self, front, left, right, speed) -> float:
        y = self(np.array([[front, left, right, speed]], dtype=np.float64))
        return float(y.reshape(-1)[0])

    def to_dict(self) -> dict:
        return {
            "hidden": list(C.HIDDEN),
            "weights": [w.tolist() for w in self.weights],
            "biases": [b.tolist() for b in self.biases],
        }

    def save_json(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def from_dict(cls, data: dict) -> "NumpyMLP":
        return cls(
            [np.array(w, dtype=np.float64) for w in data["weights"]],
            [np.array(b, dtype=np.float64) for b in data["biases"]],
        )

    @classmethod
    def from_json(cls, path: Path) -> "NumpyMLP":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def quantize_dequantize_weights(model: NumpyMLP, n_bits: int = 8) -> NumpyMLP:
    """Per-tensor symmetric int8 round-trip on every weight matrix and bias.

    Returns a float MLP whose weights equal dequant(quant(W)). This is the
    int8-dequantized artifact verified later. It is not the TFLite integer
    kernel.
    """
    qmax = (1 << (n_bits - 1)) - 1

    def qd(arr: np.ndarray) -> np.ndarray:
        maxabs = float(np.max(np.abs(arr)))
        if maxabs == 0.0:
            return arr.copy()
        scale = maxabs / qmax
        q = np.clip(np.round(arr / scale), -qmax - 1, qmax)
        return q * scale

    return NumpyMLP([qd(w) for w in model.weights], [qd(b) for b in model.biases])


def magnitude_prune(model: NumpyMLP, fraction: float, rng: np.random.Generator
                    ) -> NumpyMLP:
    """Unstructured magnitude prune of hidden Linear weights (not the last layer).

    `fraction` is the share of hidden weights set to zero. The last layer is
    left dense so the output stays usable before fine-tuning.
    """
    _ = rng
    new_w = []
    for i, w in enumerate(model.weights):
        w = w.copy()
        if i < len(model.weights) - 1 and fraction > 0:
            flat = np.abs(w).ravel()
            k = int(round(fraction * flat.size))
            if k > 0:
                thresh = np.partition(flat, k - 1)[k - 1]
                w[np.abs(w) <= thresh] = 0.0
        new_w.append(w)
    new_b = [b.copy() for b in model.biases]
    return NumpyMLP(new_w, new_b)


def sparsity(model: NumpyMLP) -> float:
    w = np.concatenate([x.ravel() for x in model.weights])
    return float(np.mean(w == 0.0))
