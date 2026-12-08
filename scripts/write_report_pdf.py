#!/usr/bin/env python3
"""Write docs/verification_report.pdf (light print theme) from the merged results."""

from __future__ import annotations

import json
from pathlib import Path

from fpdf import FPDF

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "verify" / "results" / "results.json"
TABLE = ROOT / "verify" / "results" / "table.json"
OUT = ROOT / "docs" / "verification_report.pdf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


class Report(FPDF):
    def header(self):
        self.set_font("DejaVu", "", 8)
        self.set_text_color(74, 85, 98)
        self.set_x(self.l_margin)
        self.cell(0, 6, "CoreEmpiric  ·  Edgeproof Bounds  ·  NUCLEO-H723ZG  ·  Zephyr RTOS 4.5")
        self.ln(8)

    def footer(self):
        self.set_y(-12)
        self.set_font("DejaVu", "", 8)
        self.set_text_color(74, 85, 98)
        self.cell(
            0, 8,
            f"Not a whole-system guarantee. The gate is the runtime safety layer.   Page {self.page_no()}/{{nb}}",
            align="C",
        )


def counts(d):
    if not d:
        return "-"
    return (
        f"{d.get('proven', 0)} proven  ·  {d.get('disproven', 0)} disproven  ·  "
        f"{d.get('unknown', 0)} unknown  (n={d.get('total', 0)})"
    )


def main() -> None:
    summary = json.loads(RESULTS.read_text(encoding="utf-8"))
    table = json.loads(TABLE.read_text(encoding="utf-8"))

    pdf = Report(orientation="L", format="A4", unit="mm")
    pdf.add_font("DejaVu", "", FONT)
    pdf.add_font("DejaVu", "B", FONT_B)
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    lm = pdf.l_margin
    epw = pdf.epw

    def mc(text, size=10, style="", h=5, fill=False):
        pdf.set_font("DejaVu", style, size)
        pdf.set_x(lm)
        pdf.multi_cell(epw, h, text, fill=fill)

    pdf.set_text_color(27, 31, 36)
    mc("Edgeproof Bounds", size=20, style="B", h=9)
    pdf.set_text_color(74, 85, 98)
    mc("Verification report  ·  Small models. Proven limits.", size=11, h=6)
    mc(
        "Synthetic range-sensor speed controller with a deterministic safety gate. "
        "Each row is a named artifact, a named property, and a named input region.",
        size=10, h=5,
    )
    pdf.ln(1)
    pdf.set_fill_color(246, 248, 250)
    pdf.set_text_color(27, 31, 36)
    mc("Overall.  " + counts(summary.get("overall")), size=10, h=6, fill=True)
    pdf.ln(2)

    mc("Tools", size=13, style="B", h=7)
    for k, v in (summary.get("tools") or {}).items():
        mc(f"• {k}: {v}", size=9, h=5)
    pdf.ln(1)

    mc("Properties", size=13, style="B", h=7)
    for pid, p in (summary.get("properties") or {}).items():
        mc(f"{pid}  —  {p.get('title', '')}", size=10, style="B", h=5)
        mc(p.get("words", ""), size=9, h=4.5)
        mc(p.get("math", ""), size=8, h=4.5)
        pdf.ln(1)

    mc("What each artifact's proof covers", size=13, style="B", h=7)
    for k, v in (summary.get("artifact_proof_covers") or {}).items():
        mc(f"• {k}: {v}", size=9, h=4.5)
    pdf.ln(1)

    mc("Counts by artifact", size=13, style="B", h=7)
    pdf.set_font("DejaVu", "B", 8)
    pdf.set_fill_color(240, 243, 247)
    pdf.set_x(lm)
    pdf.cell(50, 6, "Artifact", fill=True)
    pdf.cell(130, 6, "Label", fill=True)
    pdf.cell(90, 6, "Counts", fill=True)
    pdf.ln()
    pdf.set_font("DejaVu", "", 8)
    labels = summary.get("artifact_labels") or {}
    for k, v in (summary.get("by_artifact") or {}).items():
        pdf.set_x(lm)
        pdf.cell(50, 6, k)
        pdf.cell(130, 6, labels.get(k, k)[:80])
        pdf.cell(90, 6, counts(v))
        pdf.ln()
    pdf.ln(2)

    mc("Limitations", size=13, style="B", h=7)
    for line in [
        "Proofs are not a whole-system guarantee and are not a claim that the product is “safe”.",
        "α-CROWN is incomplete: “unknown” is not a proof.",
        "Marabou UNSAT is accepted as proven only after a concrete search found no violation.",
        "int8-dequant proofs cover a float graph with dequantized int8 weights, not TFLite Micro integer kernels.",
        "No on-target latency or energy figures. Those require a board measurement, which is pending.",
        "This report is not a certification, conformity, or compliance argument.",
    ]:
        mc(f"• {line}", size=9, h=4.5)

    pdf.add_page()
    mc("Full results table", size=13, style="B", h=7)
    headers = ["Property", "Region", "ε", "Artifact", "Tool", "Result", "Time", "Note"]
    widths = [22, 42, 20, 28, 26, 22, 18, 94]

    def header_row():
        pdf.set_font("DejaVu", "B", 7)
        pdf.set_fill_color(240, 243, 247)
        pdf.set_text_color(74, 85, 98)
        pdf.set_x(lm)
        for w, hdg in zip(widths, headers):
            pdf.cell(w, 6, hdg, fill=True)
        pdf.ln()
        pdf.set_text_color(27, 31, 36)

    header_row()
    colors = {"proven": (11, 122, 85), "disproven": (180, 35, 24), "unknown": (74, 85, 98)}
    pdf.set_font("DejaVu", "", 6.5)
    for r in table:
        if pdf.get_y() > 190:
            pdf.add_page()
            header_row()
            pdf.set_font("DejaVu", "", 6.5)
        eps = "band/box" if r.get("epsilon") is None else f"± {r['epsilon']:.2f}"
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
            note = str(r.get("exit_code") or "")
        time_s = "" if r.get("time_s") is None else f"{r['time_s']:.3f}s"
        vals = [
            r.get("property_id"), r.get("region_id"), eps, r.get("artifact"),
            r.get("tool"), r.get("result"), time_s, note,
        ]
        pdf.set_x(lm)
        for i, (w, val) in enumerate(zip(widths, vals)):
            if i == 5:
                pdf.set_text_color(*colors.get(str(val), (27, 31, 36)))
            else:
                pdf.set_text_color(27, 31, 36)
            pdf.cell(w, 5, str(val)[:60])
        pdf.ln()

    pdf.output(str(OUT))
    print("wrote", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
