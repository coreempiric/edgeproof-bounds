#!/usr/bin/env python3
"""Train the float controller, prune, fine-tune, and write artifacts.

Run with the auto_LiRPA / PyTorch / TensorFlow venv:
  python model/train.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import config as C  # noqa: E402
from common.generate import labelled_dataset  # noqa: E402
from common.network import (  # noqa: E402
    NumpyMLP, magnitude_prune, quantize_dequantize_weights, sparsity,
)


class SpeedNet(nn.Module):
    def __init__(self, hidden=C.HIDDEN):
        super().__init__()
        layers = []
        inn = 4
        for h in hidden:
            layers += [nn.Linear(inn, h), nn.ReLU()]
            inn = h
        layers.append(nn.Linear(inn, 1))
        self.net = nn.Sequential(*layers)

    def forward(self, x):
        return self.net(x)


def to_numpy_mlp(model: SpeedNet) -> NumpyMLP:
    weights, biases = [], []
    for m in model.net:
        if isinstance(m, nn.Linear):
            weights.append(m.weight.detach().cpu().numpy().astype(np.float64))
            biases.append(m.bias.detach().cpu().numpy().astype(np.float64))
    return NumpyMLP(weights, biases)


def load_numpy_into_torch(np_model: NumpyMLP, model: SpeedNet) -> SpeedNet:
    linears = [m for m in model.net if isinstance(m, nn.Linear)]
    assert len(linears) == len(np_model.weights)
    with torch.no_grad():
        for lin, w, b in zip(linears, np_model.weights, np_model.biases):
            lin.weight.copy_(torch.from_numpy(w.astype(np.float32)))
            lin.bias.copy_(torch.from_numpy(b.astype(np.float32)))
    return model


def rmse(model: SpeedNet, x: torch.Tensor, y: torch.Tensor) -> float:
    model.eval()
    with torch.no_grad():
        pred = model(x)
        return float(torch.sqrt(torch.mean((pred - y) ** 2)).item())


def fit(model: SpeedNet, x: torch.Tensor, y: torch.Tensor,
        epochs: int, lr: float, batch: int, seed: int,
        weight_decay: float = 1e-5) -> list[float]:
    torch.manual_seed(seed)
    ds = TensorDataset(x, y)
    loader = DataLoader(ds, batch_size=batch, shuffle=True)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)
    loss_fn = nn.SmoothL1Loss()
    history = []
    model.train()
    for _ in range(epochs):
        total = 0.0
        n = 0
        for xb, yb in loader:
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            # Soft output-range penalty, not a substitute for the gate.
            overflow = torch.relu(pred - C.V_MAX) + torch.relu(-pred)
            # Push the net to sit at or below the stop threshold when front
            # is well inside the gate's stop region, so near bands can be
            # proved. The creep band near 0.50 m is left for the gate.
            near = (xb[:, 0:1] < 0.30)
            stop_pen = torch.relu(pred - (C.P_STOP_SPEED - 1e-3)) * near.float()
            loss = loss + 0.05 * overflow.mean() + 0.8 * stop_pen.mean()
            loss.backward()
            opt.step()
            total += float(loss.item()) * len(xb)
            n += len(xb)
        history.append(total / max(n, 1))
    return history


def stop_violation_rate(np_model: NumpyMLP, n: int = 8000, seed: int = 1) -> float:
    rng = np.random.default_rng(seed)
    front = rng.uniform(C.FRONT_MIN, C.P_STOP_FRONT, size=n)
    left = rng.uniform(C.LEFT_MIN, C.LEFT_MAX, size=n)
    right = rng.uniform(C.RIGHT_MIN, C.RIGHT_MAX, size=n)
    speed = rng.uniform(C.SPEED_MIN, C.SPEED_MAX, size=n)
    x = np.stack([front, left, right, speed], axis=1)
    y = np_model(x).reshape(-1)
    return float(np.mean(y > C.P_STOP_SPEED))


def main() -> None:
    out = ROOT / "model" / "artifacts"
    out.mkdir(parents=True, exist_ok=True)

    data = labelled_dataset(60000, seed=C.SEED_TRAIN, noise_std=0.03, creep_frac=0.08)
    val = labelled_dataset(8000, seed=C.SEED_TRAIN + 7, noise_std=0.0, creep_frac=0.0)
    x = torch.from_numpy(data["x"])
    y = torch.from_numpy(data["y"])
    xv = torch.from_numpy(val["x"])
    yv = torch.from_numpy(val["y"])

    print("training float model…")
    model = SpeedNet()
    fit(model, x, y, epochs=40, lr=3e-3, batch=256, seed=C.SEED_TRAIN)
    fit(model, x, y, epochs=20, lr=8e-4, batch=256, seed=C.SEED_TRAIN + 1)
    float_rmse = rmse(model, xv, yv)
    float_np = to_numpy_mlp(model)
    float_viol = stop_violation_rate(float_np)
    print(f"  val RMSE={float_rmse:.4f} m/s   P-STOP sample violation rate={float_viol:.3f}")

    def dump(tag: str, np_model: NumpyMLP, torch_model: SpeedNet | None = None) -> None:
        np_model.save_json(out / f"{tag}.json")
        if torch_model is None:
            torch_model = load_numpy_into_torch(np_model, SpeedNet())
        torch_path = out / f"{tag}.pt"
        torch.save({"state_dict": torch_model.state_dict(), "hidden": list(C.HIDDEN)}, torch_path)
        print(f"  wrote {tag}  sparsity={sparsity(np_model):.3f}")

    dump("float", float_np, model)

    # Prune + fine-tune.
    for frac, tag, seed in ((0.50, "prune50", C.SEED_PRUNE),
                            (0.80, "prune80", C.SEED_PRUNE + 1)):
        print(f"pruning {int(frac*100)}% and fine-tuning…")
        pruned = magnitude_prune(float_np, frac, np.random.default_rng(seed))
        tm = load_numpy_into_torch(pruned, SpeedNet())
        # Fine-tune with a lower LR; zeros will move unless we mask.
        # Re-apply the prune mask after each epoch so sparsity holds.
        mask = [torch.from_numpy((w != 0).astype(np.float32)) for w in pruned.weights]

        def masked_fit(epochs, lr):
            torch.manual_seed(seed)
            ds = TensorDataset(x, y)
            loader = DataLoader(ds, batch_size=256, shuffle=True)
            opt = torch.optim.Adam(tm.parameters(), lr=lr)
            loss_fn = nn.SmoothL1Loss()
            linears = [m for m in tm.net if isinstance(m, nn.Linear)]
            for _ in range(epochs):
                tm.train()
                for xb, yb in loader:
                    opt.zero_grad()
                    pred = tm(xb)
                    overflow = torch.relu(pred - C.V_MAX) + torch.relu(-pred)
                    near = (xb[:, 0:1] < 0.30)
                    stop_pen = torch.relu(pred - (C.P_STOP_SPEED - 1e-3)) * near.float()
                    loss = loss_fn(pred, yb) + 0.05 * overflow.mean() + 0.8 * stop_pen.mean()
                    loss.backward()
                    opt.step()
                    with torch.no_grad():
                        for lin, m in zip(linears, mask):
                            lin.weight.mul_(m)

        masked_fit(25, 1e-3)
        masked_fit(10, 3e-4)
        np_p = to_numpy_mlp(tm)
        print(f"  val RMSE={rmse(tm, xv, yv):.4f}  viol={stop_violation_rate(np_p):.3f}"
              f"  sparsity={sparsity(np_p):.3f}")
        dump(tag, np_p, tm)

    print("int8 weight round-trip (per-tensor symmetric)…")
    int8_np = quantize_dequantize_weights(float_np, n_bits=8)
    int8_tm = load_numpy_into_torch(int8_np, SpeedNet())
    print(f"  val RMSE={rmse(int8_tm, xv, yv):.4f}  viol={stop_violation_rate(int8_np):.3f}")
    # Weight max-abs error vs float:
    diffs = [np.max(np.abs(a - b)) for a, b in zip(int8_np.weights, float_np.weights)]
    print(f"  max |W_int8dequant - W_float| per layer: {diffs}")
    dump("int8_dequant", int8_np, int8_tm)

    summary = {
        "float_val_rmse": float_rmse,
        "float_pstop_sample_violation_rate": float_viol,
        "int8_dequant_pstop_sample_violation_rate": stop_violation_rate(int8_np),
        "notes": (
            "int8_dequant is a float graph with int8 weights dequantized; "
            "it is not the TFLite Micro integer kernel."
        ),
    }
    (out / "train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("done", summary)


if __name__ == "__main__":
    main()
