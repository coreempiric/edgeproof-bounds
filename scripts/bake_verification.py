#!/usr/bin/env python3
"""Copy the slim verification table into the firmware baked JSON."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "verify" / "results" / "results.json"
TABLE = ROOT / "verify" / "results" / "table.json"
DST = ROOT / "src" / "generated" / "verification.json"
SIM_DST = ROOT / "sim" / "static" / "verification.json"


def main() -> None:
    DST.parent.mkdir(parents=True, exist_ok=True)
    if SRC.exists():
        data = json.loads(SRC.read_text(encoding="utf-8"))
        data.pop("rows", None)
        if TABLE.exists():
            data["table"] = json.loads(TABLE.read_text(encoding="utf-8"))
        payload = json.dumps(data)
    elif TABLE.exists():
        payload = json.dumps({"table": json.loads(TABLE.read_text(encoding="utf-8"))})
    else:
        payload = json.dumps({"table": [], "note": "verification results not generated yet"})
    DST.write_text(payload, encoding="utf-8")
    SIM_DST.write_text(payload, encoding="utf-8")
    print("baked", DST, "bytes", len(payload))


if __name__ == "__main__":
    main()
