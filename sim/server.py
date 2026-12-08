#!/usr/bin/env python3
"""PC simulator: same view-only dashboard the board serves over Ethernet.

    python sim/server.py
    # then open http://127.0.0.1:8080
"""

from __future__ import annotations

import json
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import config as C  # noqa: E402
from common.gate import apply_gate  # noqa: E402
from common.generate import SCENARIO_IDS, SCENARIO_INFO, scenario_step  # noqa: E402
from common.network import NumpyMLP  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
ART = ROOT / "model" / "artifacts"
RESULTS = ROOT / "verify" / "results"


class Simulator:
    def __init__(self):
        self.lock = threading.Lock()
        self.models = {tag: NumpyMLP.from_json(ART / f"{tag}.json")
                       for tag in C.ARTIFACTS if (ART / f"{tag}.json").exists()}
        self.artifact = "float" if "float" in self.models else next(iter(self.models))
        self.scenario = "obstacle_ahead"
        self.t = 0.0
        self.clock = 0.0
        self.dt = 0.10
        self.playing = True
        self.mode = "scenario"  # or "replay"
        self.replay = None
        self.history: list[dict] = []
        self._last = None
        self.board_run = "pending"  # counterexample replay on target is pending
        self._tick_once()

    def _eval(self, front, left, right, speed) -> dict:
        model = self.models[self.artifact]
        proposal = model.predict_one(front, left, right, speed)
        gate = apply_gate(front, left, right, speed, proposal)
        return {
            "t": self.t,
            "front": front,
            "left": left,
            "right": right,
            "speed": speed,
            "proposal": proposal,
            "gated": gate.gated,
            "reason": gate.reason,
            "hard_stop": gate.hard_stop,
            "clearance_cap": gate.clearance_cap,
            "side_cap": gate.side_cap,
            "caught": gate.hard_stop and proposal > C.P_STOP_SPEED,
        }

    def _tick_once(self) -> dict:
        if self.mode == "replay" and self.replay is not None:
            inp = self.replay["input"]
            # Hold the counterexample sensors; t still advances so the
            # strip chart records a flat line at the violating point.
            front = inp["front"]
            left = inp["left"]
            right = inp["right"]
            speed = inp["speed"]
        else:
            front, left, right, speed = scenario_step(self.scenario, self.t)
        row = self._eval(front, left, right, speed)
        row["t"] = self.clock
        row["mode"] = self.mode
        row["scenario"] = self.scenario
        row["artifact"] = self.artifact
        self._last = row
        self.history.append(row)
        self.history = self.history[-300:]
        return row

    def advance(self, now: float) -> None:
        with self.lock:
            if not self.playing:
                return
            # Catch up at most 5 steps if the client is slow.
            steps = 0
            while self._wall is not None and now - self._wall >= self.dt and steps < 5:
                self.t += self.dt
                self.clock += self.dt
                if self.mode == "scenario" and self.t > 24.0:
                    self.t = 0.0
                    # Keep the trace; clock stays monotonic so the chart does not jump.
                self._tick_once()
                self._wall += self.dt
                steps += 1
            if self._wall is None:
                self._wall = now

    def set_scenario(self, name: str) -> None:
        if name not in SCENARIO_IDS:
            raise ValueError(name)
        with self.lock:
            self.scenario = name
            self.mode = "scenario"
            self.replay = None
            self.t = 0.0
            self.clock = 0.0
            self.history.clear()
            self._wall = time.monotonic()
            self.playing = True
            self._tick_once()

    def set_artifact(self, tag: str) -> None:
        if tag not in self.models:
            raise ValueError(tag)
        with self.lock:
            self.artifact = tag
            self.history.clear()
            self._tick_once()

    def start_replay(self, payload: dict) -> None:
        with self.lock:
            self.mode = "replay"
            self.replay = payload
            self.t = 0.0
            self.clock = 0.0
            self.history.clear()
            self.playing = True
            self._wall = time.monotonic()
            self._tick_once()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "source": "pc_simulator",
                "board_run": self.board_run,
                "artifact": self.artifact,
                "scenario": self.scenario,
                "mode": self.mode,
                "playing": self.playing,
                "t": self.t,
                "current": self._last,
                "history": list(self.history),
                "replay": self.replay,
                "hardware": {
                    "board": "NUCLEO-H723ZG (STM32H723ZG)",
                    "rtos": "Zephyr RTOS 4.5",
                    "runtime": "TensorFlow Lite Micro",
                    "note": (
                        "This page is served by the PC simulator. "
                        "On-target counterexample replay is pending a board run."
                    ),
                },
            }

    _wall = None


SIM = Simulator()


def load_verification() -> dict:
    path = RESULTS / "results.json"
    table = RESULTS / "table.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        # Do not send the full raw rows (large); the slim table is enough.
        data = {k: v for k, v in data.items() if k != "rows"}
        if table.exists():
            data["table"] = json.loads(table.read_text(encoding="utf-8"))
        else:
            data["table"] = []
        return data
    if table.exists():
        return {"table": json.loads(table.read_text(encoding="utf-8"))}
    return {"table": [], "overall": None, "note": "verification results not generated yet"}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC), **kwargs)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        n = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def do_GET(self):
        SIM.advance(time.monotonic())
        path = urlparse(self.path).path
        if path == "/api/status":
            return self._json(SIM.snapshot())
        if path == "/api/verification":
            return self._json(load_verification())
        if path == "/api/config":
            return self._json({
                "artifacts": [
                    {"id": a, "label": C.ARTIFACT_LABELS[a],
                     "covers": C.ARTIFACT_PROOF_COVERS[a]}
                    for a in C.ARTIFACTS if a in SIM.models
                ],
                "scenarios": [
                    {"id": s, **SCENARIO_INFO[s]} for s in SCENARIO_IDS
                ],
                "gate": {
                    "stop_range_m": C.GATE_STOP_RANGE,
                    "stop_speed_m_s": C.P_STOP_SPEED,
                    "v_max_m_s": C.V_MAX,
                    "decel_m_s2": C.GATE_DECEL,
                    "side_full_m": C.GATE_SIDE_FULL,
                },
                "hardware": {
                    "board": "NUCLEO-H723ZG",
                    "mcu": "STM32H723ZG",
                    "rtos": "Zephyr RTOS 4.5",
                },
            })
        if path in ("/", "/index.html"):
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self._read_json()
        except Exception:
            return self._json({"error": "invalid json"}, 400)
        try:
            if path == "/api/scenario":
                SIM.set_scenario(data["id"])
            elif path == "/api/artifact":
                SIM.set_artifact(data["id"])
            elif path == "/api/replay":
                # Payload is either a full cex object or {input: {...}, ...}
                cex = data.get("counterexample", data)
                if "input" not in cex:
                    return self._json({"error": "replay needs an input vector"}, 400)
                SIM.start_replay(cex)
            elif path == "/api/play":
                with SIM.lock:
                    SIM.playing = bool(data.get("playing", True))
                    SIM._wall = time.monotonic()
            else:
                return self._json({"error": "not found"}, 404)
        except (ValueError, KeyError) as exc:
            return self._json({"error": str(exc)}, 400)
        return self._json(SIM.snapshot())


def main() -> None:
    host = "0.0.0.0"
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Edgeproof Bounds · PC simulator at http://127.0.0.1:{port}  (view-only dashboard)")
    print(f"  CoreEmpiric · models: {list(SIM.models)}  source: PC simulator, not a board run")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstop")


if __name__ == "__main__":
    main()
