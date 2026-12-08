#!/usr/bin/env python3
"""Record the PC-simulator dashboard via one Chrome CDP session + ffmpeg.

The clip is labelled as a PC simulator recording, not a board run.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "docs" / "media"
FRAMES = MEDIA / "frames"

WIDTH, HEIGHT = 1440, 1200
FPS = 8


def http_json(url, data=None):
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json"} if body else {},
        method="GET" if body is None else "POST",
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read().decode())


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    base = f"http://127.0.0.1:{port}"
    MEDIA.mkdir(parents=True, exist_ok=True)
    if FRAMES.exists():
        shutil.rmtree(FRAMES)
    FRAMES.mkdir()

    http_json(base + "/api/scenario", {"id": "obstacle_ahead"})
    http_json(base + "/api/artifact", {"id": "float"})
    http_json(base + "/api/play", {"playing": True})

    import base64
    import websocket  # type: ignore

    td = tempfile.mkdtemp(prefix="edgeproof-cdp-")
    chrome = subprocess.Popen(
        ["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
         "--hide-scrollbars", f"--user-data-dir={td}",
         "--remote-debugging-port=9339",
         f"--window-size={WIDTH},{HEIGHT}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    ws = None
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen("http://127.0.0.1:9339/json/version", timeout=1)
                break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError("Chrome CDP did not start")
        tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9339/json"))
        tab = [t for t in tabs if t.get("type") == "page"][0]
        ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=60)
        mid = [0]

        def call(method, **params):
            mid[0] += 1
            i = mid[0]
            ws.send(json.dumps({"id": i, "method": method, "params": params}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == i:
                    return msg

        call("Page.enable")
        call("Network.enable")
        call("Network.setCacheDisabled", cacheDisabled=True)
        call("Emulation.setDeviceMetricsOverride",
             width=WIDTH, height=HEIGHT, deviceScaleFactor=1, mobile=False)
        call("Page.navigate", url=base + "/")
        time.sleep(2.0)
        # Let the obstacle-ahead descent accumulate before the first frame.
        time.sleep(5.0)

        def shot(path: Path):
            r = call("Page.captureScreenshot", format="png", captureBeyondViewport=False)
            path.write_bytes(base64.b64decode(r["result"]["data"]))

        n = 0
        markers = {}

        def capture(seconds, tag=None):
            nonlocal n
            start = n
            for i in range(seconds * FPS):
                out = FRAMES / f"f{n:04d}.png"
                shot(out)
                n += 1
                time.sleep(1.0 / FPS)
            if tag:
                markers[tag] = start + (n - start) // 2
            return start, n

        # Front is already falling (~t=7 after warmup). Record the drop and recover start.
        capture(10, "dashboard")
        http_json(base + "/api/scenario", {"id": "closing_gap"})
        # Walk front down through the 0.50 m stop so proposal and gate split.
        time.sleep(1.0)
        capture(16, "trace")
        ver = http_json(base + "/api/verification")
        rows = [r for r in ver.get("table", [])
                if r.get("result") == "disproven" and r.get("property_id") == "P-STOP"
                and r.get("counterexample") and r.get("artifact") == "float"]
        if rows:
            http_json(base + "/api/replay", rows[0]["counterexample"])
        capture(8, "replay")
        # Show the verification table.
        call("Runtime.evaluate", expression="document.querySelector('.table-wrap')?.scrollIntoView({block:'start'})")
        time.sleep(0.4)
        capture(5, "table")

        def copy_marker(tag, dest):
            idx = markers.get(tag, 0)
            src = FRAMES / f"f{idx:04d}.png"
            if src.exists():
                shutil.copy(src, dest)

        copy_marker("dashboard", MEDIA / "dashboard.png")
        copy_marker("trace", MEDIA / "trace.png")
        copy_marker("replay", MEDIA / "replay.png")
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        chrome.kill()
        try:
            chrome.wait(timeout=3)
        except Exception:
            chrome.kill()
        shutil.rmtree(td, ignore_errors=True)

    mp4 = MEDIA / "demo.mp4"
    gif = MEDIA / "demo.gif"
    subprocess.check_call([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i", str(FRAMES / "f%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22",
        "-vf", f"scale={WIDTH}:-2", str(mp4),
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pal = FRAMES / "palette.png"
    subprocess.check_call([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i", str(FRAMES / "f%04d.png"),
        "-vf", "fps=8,scale=960:-1:flags=lanczos,palettegen=stats_mode=diff",
        str(pal),
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i", str(FRAMES / "f%04d.png"),
        "-i", str(pal),
        "-lavfi", "fps=8,scale=960:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer",
        str(gif),
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("wrote", mp4, mp4.stat().st_size, "and", gif, gif.stat().st_size)


if __name__ == "__main__":
    main()
