#!/usr/bin/env python3
"""Build a light-print verification report and print it to PDF with Chrome."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "verify" / "results" / "results.json"
TABLE = ROOT / "verify" / "results" / "table.json"
OUT_HTML = ROOT / "docs" / "verification_report.html"
OUT_PDF = ROOT / "docs" / "verification_report.pdf"


def esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def main() -> None:
    summary = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    table = json.loads(TABLE.read_text(encoding="utf-8")) if TABLE.exists() else summary.get("table", [])
    overall = summary.get("overall", {})
    by_art = summary.get("by_artifact", {})
    covers = summary.get("artifact_proof_covers", {})
    labels = summary.get("artifact_labels", {})
    props = summary.get("properties", {})
    tools = summary.get("tools", {})

    rows_html = []
    for r in table:
        eps = "band / box" if r.get("epsilon") is None else f"± {r['epsilon']:.2f}"
        note = ""
        if r.get("result") == "disproven" and r.get("counterexample"):
            c = r["counterexample"]
            inp = c.get("input") or {}
            y = c.get("model_output", c.get("solver_output"))
            if "front" in inp:
                note = f"cex front={inp['front']:.3f} y={y:.3f}" if y is not None else "cex"
        elif r.get("lb") is not None and r.get("ub") is not None:
            note = f"lb {r['lb']:.3f}  ub {r['ub']:.3f}"
        else:
            note = r.get("exit_code") or ""
        cls = r.get("result", "")
        time_cell = "" if r.get("time_s") is None else f"{r['time_s']:.3f} s"
        rows_html.append(
            "<tr>"
            f"<td>{esc(r.get('property_id'))}</td>"
            f"<td>{esc(r.get('region_id'))}</td>"
            f"<td>{esc(eps)}</td>"
            f"<td>{esc(r.get('artifact'))}</td>"
            f"<td>{esc(r.get('tool'))}</td>"
            f"<td class='{cls}'>{esc(r.get('result'))}</td>"
            f"<td>{esc(time_cell)}</td>"
            f"<td>{esc(note)}</td>"
            "</tr>"
        )

    def counts(d):
        if not d:
            return "—"
        return (f"{d.get('proven', 0)} proven · "
                f"{d.get('disproven', 0)} disproven · "
                f"{d.get('unknown', 0)} unknown "
                f"(n={d.get('total', 0)})")

    art_rows = []
    for k, v in by_art.items():
        art_rows.append(f"<tr><td>{esc(k)}</td><td>{esc(labels.get(k, k))}</td><td>{esc(counts(v))}</td></tr>")

    prop_html = []
    for pid, p in props.items():
        prop_html.append(
            f"<h3>{esc(pid)} — {esc(p.get('title', ''))}</h3>"
            f"<p>{esc(p.get('words', ''))}</p>"
            f"<p class='math'>{esc(p.get('math', ''))}</p>"
        )

    cover_html = "".join(f"<li><strong>{esc(k)}</strong> — {esc(v)}</li>" for k, v in covers.items())

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Edgeproof Bounds · Verification report</title>
<style>
  @page {{ size: A4; margin: 16mm; }}
  body {{ font-family: "IBM Plex Sans", "Segoe UI", "Helvetica Neue", sans-serif;
         color: #1b1f24; background: #fff; font-size: 10.5pt; line-height: 1.45; }}
  h1 {{ font-size: 18pt; margin: 0 0 4px; }}
  h2 {{ font-size: 13pt; margin: 22px 0 8px; border-bottom: 1px solid #d7dde5; padding-bottom: 4px; }}
  h3 {{ font-size: 11pt; margin: 14px 0 4px; }}
  .kicker {{ color: #4a5562; font-size: 10pt; letter-spacing: 0.06em; text-transform: uppercase; }}
  .box {{ background: #f6f8fa; border: 1px solid #d7dde5; border-radius: 6px; padding: 10px 12px; margin: 10px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 8.5pt; }}
  th, td {{ border-bottom: 1px solid #e3e8ee; text-align: left; padding: 4px 6px; vertical-align: top; }}
  th {{ background: #f0f3f7; font-size: 8pt; letter-spacing: 0.04em; text-transform: uppercase; color: #4a5562; }}
  td.proven {{ color: #0b7a55; font-weight: 600; }}
  td.disproven {{ color: #b42318; font-weight: 600; }}
  td.unknown {{ color: #4a5562; font-weight: 600; }}
  .math {{ font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 9pt; color: #243041; }}
  .muted {{ color: #4a5562; }}
  footer {{ margin-top: 24px; font-size: 8.5pt; color: #4a5562; }}
</style>
</head>
<body>
  <div class="kicker">CoreEmpiric · Edgeproof Bounds</div>
  <h1>Edgeproof Bounds</h1>
  <p class="muted" style="margin-top:0">Verification report · Small models. Proven limits.</p>
  <p class="muted">NUCLEO-H723ZG · Zephyr RTOS 4.5 · TFLite Micro. Synthetic range-sensor controller with a deterministic safety gate.</p>

  <div class="box">
    <strong>Overall.</strong> {esc(counts(overall))}<br>
    Each row is a named artifact, a named property, and a named input region.
    A proof is not a whole-system guarantee. The gate is the runtime safety layer.
  </div>

  <h2>Tools</h2>
  <ul>
    {''.join(f'<li><strong>{esc(k)}</strong> — {esc(v)}</li>' for k, v in tools.items())}
  </ul>

  <h2>Properties</h2>
  {''.join(prop_html) or '<p>See docs/properties.md.</p>'}

  <h2>What each artifact’s proof covers</h2>
  <ul>{cover_html or '<li>See docs/verification_method.md.</li>'}</ul>

  <h2>Counts by artifact</h2>
  <table>
    <thead><tr><th>Artifact</th><th>Label</th><th>Counts</th></tr></thead>
    <tbody>
      {''.join(art_rows) or '<tr><td colspan="3">Results not merged yet.</td></tr>'}
    </tbody>
  </table>

  <h2>Full results table</h2>
  <table>
    <thead>
      <tr>
        <th>Property</th><th>Region</th><th>ε</th><th>Artifact</th>
        <th>Tool</th><th>Result</th><th>Time</th><th>Bound / note</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html) or '<tr><td colspan="8">Results not merged yet.</td></tr>'}
    </tbody>
  </table>

  <h2>Limitations</h2>
  <ul>
    <li>α-CROWN is incomplete: “unknown” is not a proof.</li>
    <li>Marabou UNSAT is accepted as proven only after a concrete search found no violation. A concrete violation overrides an UNSAT.</li>
    <li>int8-dequant proofs cover a float graph with dequantized int8 weights, not TFLite Micro integer kernels.</li>
    <li>No on-target latency or energy figures. Those require a board measurement, which is pending.</li>
    <li>This report is not a certification, conformity, or compliance argument.</li>
  </ul>

  <footer>
    CoreEmpiric internal · Edgeproof Bounds · print of the merged results table.
  </footer>
</body>
</html>
"""
    OUT_HTML.write_text(html, encoding="utf-8")
    print("wrote", OUT_HTML)
    # PDF is generated by write_report_pdf.py (light print theme, no Chrome).
    import subprocess, sys
    wr = ROOT / "scripts" / "write_report_pdf.py"
    # Prefer a venv that has fpdf2 if this interpreter does not.
    pdf_py = sys.executable
    try:
        __import__("fpdf")
    except ImportError:
        alt = Path("/tmp/pdfvenv/bin/python")
        if alt.exists():
            pdf_py = str(alt)
    subprocess.check_call([pdf_py, str(wr)])
    return

    with tempfile.TemporaryDirectory() as td:
        cmd = [
            "google-chrome",
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--hide-scrollbars",
            f"--user-data-dir={td}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={OUT_PDF}",
            f"file://{OUT_HTML}",
        ]
        subprocess.check_call(cmd)
    print("wrote", OUT_PDF, "bytes", OUT_PDF.stat().st_size)


if __name__ == "__main__":
    main()
