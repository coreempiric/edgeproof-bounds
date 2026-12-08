/* View-only dashboard for the speed-gate controller. */
const $ = (id) => document.getElementById(id);

const state = {
  config: null,
  verification: null,
  filters: { property_id: "all", artifact: "all", tool: "all", result: "all" },
};

function fmt(n, d = 2) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toFixed(d);
}

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(url + " " + r.status);
  return r.json();
}

async function postJSON(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(url + " " + r.status);
  return r.json();
}

function fillSelect(sel, items, valueKey, labelKey, current) {
  sel.innerHTML = "";
  for (const it of items) {
    const o = document.createElement("option");
    o.value = it[valueKey];
    o.textContent = it[labelKey];
    sel.appendChild(o);
  }
  if (current) sel.value = current;
}

/* ---------------- scene canvas ---------------- */
function drawScene(canvas, cur, gateStop) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#0a0e14";
  ctx.fillRect(0, 0, w, h);

  const hudH = 32;
  const box = { x: 80, y: 28, w: w - 160, h: h - 48 - hudH };

  ctx.fillStyle = "#151c26";
  ctx.fillRect(box.x, box.y, box.w, box.h);
  ctx.strokeStyle = "#2a3a4c";
  ctx.lineWidth = 2;
  ctx.strokeRect(box.x, box.y, box.w, box.h);

  const cx = box.x + box.w * 0.18, cy = box.y + box.h * 0.5;
  const scale = 52;

  const front = cur ? cur.front : 0;
  const left = cur ? cur.left : 0;
  const right = cur ? cur.right : 0;

  const stopX = cx + gateStop * scale;
  ctx.strokeStyle = "#f07178";
  ctx.setLineDash([5, 5]);
  ctx.beginPath(); ctx.moveTo(stopX, box.y + 8); ctx.lineTo(stopX, box.y + box.h - 8); ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = "#f07178";
  ctx.font = "11px sans-serif";
  const stopLabel = "stop 0.50 m";
  const slw = ctx.measureText(stopLabel).width;
  let slx = stopX + 6;
  if (slx + slw > box.x + box.w - 8) slx = stopX - slw - 6;
  ctx.fillText(stopLabel, slx, box.y + 18);

  function beam(angle, dist, color) {
    let x2 = cx + Math.cos(angle) * dist * scale;
    let y2 = cy + Math.sin(angle) * dist * scale;
    const m = 10;
    x2 = Math.max(box.x + m, Math.min(box.x + box.w - m, x2));
    y2 = Math.max(box.y + m, Math.min(box.y + box.h - m, y2));
    ctx.strokeStyle = color;
    ctx.globalAlpha = 0.35;
    ctx.lineWidth = 14;
    ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(x2, y2); ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(x2, y2); ctx.stroke();
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.arc(x2, y2, 4, 0, Math.PI * 2); ctx.fill();
    return { x2, y2 };
  }
  const fEnd = beam(0, front, "#6ea8ff");
  beam(-Math.PI / 2, left, "#3ee0b0");
  beam(Math.PI / 2, right, "#f5a524");

  ctx.fillStyle = "#d9e2ec";
  ctx.fillRect(fEnd.x2 - 6, fEnd.y2 - 18, 12, 36);

  ctx.fillStyle = "#1c2a3a";
  ctx.strokeStyle = "#6ea8ff";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.roundRect(cx - 28, cy - 14, 40, 28, 5);
  ctx.fill(); ctx.stroke();

  // Readout bar — labels live here so they never sit on the beams.
  ctx.fillStyle = "#0d1218";
  ctx.fillRect(0, h - hudH, w, hudH);
  ctx.strokeStyle = "#243040";
  ctx.beginPath(); ctx.moveTo(0, h - hudH); ctx.lineTo(w, h - hudH); ctx.stroke();
  ctx.font = "12px sans-serif";
  const items = [
    ["#6ea8ff", "front  " + fmt(front) + " m"],
    ["#3ee0b0", "left  " + fmt(left) + " m"],
    ["#f5a524", "right  " + fmt(right) + " m"],
    ["#f07178", "stop  0.50 m"],
  ];
  let x = 16;
  const y = h - 11;
  for (const [color, text] of items) {
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.arc(x + 4, y - 4, 4, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#c5d0dc";
    ctx.fillText(text, x + 14, y);
    x += ctx.measureText(text).width + 36;
  }
}

function drawChart(canvas, history, gateStop) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#0a0e14";
  ctx.fillRect(0, 0, w, h);

  const padL = 48, padR = 48, padT = 28, padB = 28;
  const maxR = 4, maxV = 2;
  const plotW = w - padL - padR, plotH = h - padT - padB;
  const stop = gateStop || 0.5;

  ctx.font = "11px sans-serif";
  ctx.fillStyle = "#6ea8ff"; ctx.fillText("front range", padL, 16);
  ctx.fillStyle = "#8b9aab"; ctx.fillText("m", padL + 78, 16);
  ctx.fillStyle = "#e8c36a"; ctx.fillText("proposal", w - padR - 150, 16);
  ctx.fillStyle = "#3ee0b0"; ctx.fillText("gate", w - padR - 80, 16);
  ctx.fillStyle = "#f07178"; ctx.fillText("stop " + stop.toFixed(2) + " m", padL + 110, 16);

  if (!history || history.length < 2) {
    ctx.fillStyle = "#5b6b7c";
    ctx.fillText("Waiting for trace…", padL, padT + 20);
    return;
  }

  const x0 = history[0].t, x1 = history[history.length - 1].t;
  const span = Math.max(x1 - x0, 0.1);
  const X = (t) => padL + ((t - x0) / span) * plotW;
  const YR = (r) => padT + (1 - Math.max(0, Math.min(maxR, r)) / maxR) * plotH;
  const YV = (v) => padT + (1 - Math.max(0, Math.min(maxV, v)) / maxV) * plotH;

  ctx.strokeStyle = "#1c2733";
  ctx.lineWidth = 1;
  ctx.font = "10px sans-serif";
  for (let r = 0; r <= maxR; r += 1) {
    const y = YR(r);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
    ctx.fillStyle = "#6ea8ff";
    ctx.fillText(r.toFixed(0), 10, y + 3);
  }
  ctx.fillStyle = "#5b6b7c";
  ctx.fillText("m", 10, padT - 8);
  for (let v = 0; v <= maxV; v += 0.5) {
    const y = YV(v);
    ctx.fillStyle = "#8b9aab";
    const label = v.toFixed(1);
    ctx.fillText(label, w - padR + 8, y + 3);
  }
  ctx.fillStyle = "#8b9aab";
  ctx.fillText("m/s", w - padR + 8, padT - 8);

  // Stop threshold on the range axis.
  const yStop = YR(stop);
  ctx.strokeStyle = "rgba(240,113,120,0.85)";
  ctx.setLineDash([5, 4]);
  ctx.beginPath(); ctx.moveTo(padL, yStop); ctx.lineTo(w - padR, yStop); ctx.stroke();
  ctx.setLineDash([]);

  // Fill where the gate cuts the proposal.
  ctx.beginPath();
  history.forEach((row, i) => {
    const x = X(row.t), y = YV(row.proposal);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  for (let i = history.length - 1; i >= 0; i--) {
    const row = history[i];
    ctx.lineTo(X(row.t), YV(row.gated));
  }
  ctx.closePath();
  ctx.fillStyle = "rgba(240,113,120,0.14)";
  ctx.fill();

  function stroke(key, color, mapY, width) {
    ctx.beginPath();
    history.forEach((row, i) => {
      const x = X(row.t), y = mapY(row[key]);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }
  stroke("front", "#6ea8ff", YR, 2.5);
  stroke("proposal", "#e8c36a", YV, 2);
  stroke("gated", "#3ee0b0", YV, 2.5);

  // Time ticks.
  ctx.fillStyle = "#5b6b7c";
  ctx.font = "10px sans-serif";
  const ticks = 4;
  for (let i = 0; i <= ticks; i++) {
    const t = x0 + (span * i) / ticks;
    const x = X(t);
    ctx.fillText(t.toFixed(0) + " s", x - 8, h - 8);
  }
}

function capsFrom(cur, gate) {
  const stop = (gate && gate.stop_range_m) || 0.5;
  const decel = (gate && gate.decel_m_s2) || 1.5;
  const vmax = (gate && gate.v_max_m_s) || 2.0;
  const sideFull = (gate && gate.side_full_m) || 0.4;
  const front = cur.front || 0;
  const side = Math.min(cur.left || 0, cur.right || 0);
  let capC = 0;
  if (front > stop) capC = Math.min(vmax, Math.sqrt(2 * decel * (front - stop)));
  let capS = 0;
  if (side > 0) capS = side >= sideFull ? vmax : vmax * (side / sideFull);
  if (cur.clearance_cap != null) capC = cur.clearance_cap;
  if (cur.side_cap != null) capS = cur.side_cap;
  return { capC, capS };
}

function renderStatus(snap) {
  const cur = snap.current || {};
  const gate = (state.config && state.config.gate) || {};
  $("proposal").textContent = fmt(cur.proposal);
  $("gated").textContent = fmt(cur.gated);
  $("reason").textContent = cur.reason || "—";
  const pill = $("status-pill");
  let kind = "accepted", label = "Accepted";
  if (cur.hard_stop) { kind = "stop"; label = "Hard stop"; }
  else if (cur.reason && String(cur.reason).indexOf("clipped") === 0) { kind = "clipped"; label = "Clipped"; }
  pill.className = "status-pill " + kind;
  pill.textContent = label;
  const caps = capsFrom(cur, gate);
  $("cap-c").textContent = fmt(caps.capC) + " m/s";
  $("cap-s").textContent = fmt(caps.capS) + " m/s";
  $("s-front").textContent = fmt(cur.front) + " m";
  $("s-left").textContent = fmt(cur.left) + " m";
  $("s-right").textContent = fmt(cur.right) + " m";
  $("s-speed").textContent = fmt(cur.speed) + " m/s";
  $("caught").classList.toggle("hidden", !cur.caught);
  const info = (state.config && state.config.scenarios || []).find((s) => s.id === snap.scenario);
  $("scene-blurb").textContent = snap.mode === "replay"
    ? "Replaying a counterexample on the PC simulator."
    : (info ? info.blurb : "");
  $("source-badge").textContent = snap.source === "pc_simulator" ? "PC simulator" : "board";
  if ($("scenario") && snap.scenario && $("scenario").value !== snap.scenario && snap.mode !== "replay") {
    $("scenario").value = snap.scenario;
  }
  if ($("artifact") && snap.artifact) $("artifact").value = snap.artifact;
  const stop = gate.stop_range_m || 0.5;
  drawScene($("scene"), cur, stop);
  drawChart($("chart"), snap.history || [], stop);
  if (snap.mode === "replay" && snap.replay) {
    const y = snap.replay.model_output;
    $("replay-status").textContent = "Holding counterexample  ·  model y = " + fmt(y) + " m/s";
  } else {
    $("replay-status").textContent = "";
  }
}

/* ---------------- verification table ---------------- */
function resultClass(r) { return "result " + r; }

function formatEps(eps) {
  if (eps === null || eps === undefined) return "band / box";
  return "± " + Number(eps).toFixed(2);
}

function boundNote(row) {
  if (row.counterexample && row.result === "disproven") {
    const c = row.counterexample;
    const inp = c.input || {};
    const y = c.model_output != null ? c.model_output : c.solver_output;
    return "cex front=" + fmt(inp.front) + " y=" + fmt(y, 3);
  }
  if (row.lb != null && row.ub != null) {
    return "lb " + fmt(row.lb, 3) + "  ub " + fmt(row.ub, 3);
  }
  return row.exit_code || "—";
}

function applyFilters(rows) {
  const f = state.filters;
  return rows.filter((r) => {
    if (f.property_id !== "all" && r.property_id !== f.property_id) return false;
    if (f.artifact !== "all" && r.artifact !== f.artifact) return false;
    if (f.tool !== "all" && r.tool !== f.tool) return false;
    if (f.result !== "all" && r.result !== f.result) return false;
    return true;
  });
}

function chips(container, key, options) {
  container.innerHTML = "";
  for (const [value, label] of options) {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "chip" + (state.filters[key] === value ? " on" : "");
    el.textContent = label;
    el.addEventListener("click", () => {
      state.filters[key] = value;
      renderTable();
      chips(container, key, options);
    });
    container.appendChild(el);
  }
}

function renderTable() {
  const v = state.verification;
  const tbody = $("vtable").querySelector("tbody");
  tbody.innerHTML = "";
  if (!v || !v.table) {
    $("counts").textContent = "Verification results not loaded yet.";
    return;
  }
  const rows = applyFilters(v.table);
  const n = { proven: 0, disproven: 0, unknown: 0 };
  for (const r of rows) n[r.result] = (n[r.result] || 0) + 1;
  $("counts").textContent =
    rows.length + " shown  ·  " + n.proven + " proven  ·  " +
    n.disproven + " disproven  ·  " + n.unknown + " unknown / timeout";

  for (const r of rows) {
    const tr = document.createElement("tr");
    tr.innerHTML =
      "<td>" + r.property_id + "</td>" +
      "<td>" + r.region_id + "</td>" +
      "<td>" + formatEps(r.epsilon) + "</td>" +
      "<td>" + r.artifact + "</td>" +
      "<td>" + r.tool + "</td>" +
      "<td><span class=\"" + resultClass(r.result) + "\">" + r.result + "</span></td>" +
      "<td>" + (r.time_s != null ? Number(r.time_s).toFixed(3) + " s" : "—") + "</td>" +
      "<td>" + boundNote(r) + "</td>";
    tbody.appendChild(tr);
  }

  const covers = v.artifact_proof_covers || {};
  $("covers-note").textContent = Object.keys(covers).map((k) => k + ": " + covers[k]).join("  ·  ");
}

function fillCexList(v) {
  const sel = $("cex-list");
  sel.innerHTML = "";
  const rows = (v && v.table) ? v.table.filter((r) => r.result === "disproven" && r.counterexample && r.property_id === "P-STOP") : [];
  const seen = new Set();
  for (const r of rows) {
    const c = r.counterexample;
    const key = r.artifact + ":" + (c.input && c.input.front);
    if (seen.has(key)) continue;
    seen.add(key);
    const o = document.createElement("option");
    o.value = JSON.stringify({ ...c, artifact: r.artifact, id: r.id, tool: r.tool });
    const y = c.model_output != null ? c.model_output : c.solver_output;
    o.textContent = r.artifact + "  ·  " + r.region_id + "  ·  front " + fmt(c.input.front) + " m  ·  y " + fmt(y, 3) + " m/s";
    sel.appendChild(o);
  }
  if (!sel.options.length) {
    const o = document.createElement("option");
    o.textContent = "No P-STOP counterexamples in the results table yet";
    o.value = "";
    sel.appendChild(o);
  }
}

async function init() {
  state.config = await getJSON("/api/config");
  fillSelect($("scenario"), state.config.scenarios, "id", "title");
  fillSelect(
    $("artifact"),
    state.config.artifacts.map((a) => ({ id: a.id, label: a.id })),
    "id", "label"
  );
  $("scenario").addEventListener("change", () => postJSON("/api/scenario", { id: $("scenario").value }));
  $("artifact").addEventListener("change", () => postJSON("/api/artifact", { id: $("artifact").value }));
  $("btn-replay").addEventListener("click", () => {
    const raw = $("cex-list").value;
    if (!raw) return;
    const cex = JSON.parse(raw);
    if (cex.artifact) postJSON("/api/artifact", { id: cex.artifact });
    postJSON("/api/replay", cex);
  });

  try {
    state.verification = await getJSON("/api/verification");
  } catch (e) {
    state.verification = { table: [] };
  }
  chips($("filt-prop"), "property_id", [
    ["all", "all properties"], ["P-STOP", "P-STOP"], ["P-RANGE", "P-RANGE"], ["P-MONO", "P-MONO"],
  ]);
  chips($("filt-art"), "artifact", [
    ["all", "all artifacts"], ["float", "float"], ["int8_dequant", "int8-dequant"], ["prune50", "prune 50%"], ["prune80", "prune 80%"],
  ]);
  chips($("filt-tool"), "tool", [
    ["all", "all tools"], ["alpha-CROWN", "α-CROWN"], ["Marabou", "Marabou"],
  ]);
  chips($("filt-res"), "result", [
    ["all", "all results"], ["proven", "proven"], ["disproven", "disproven"], ["unknown", "unknown"],
  ]);
  renderTable();
  fillCexList(state.verification);

  async function poll() {
    try {
      const snap = await getJSON("/api/status");
      renderStatus(snap);
    } catch (e) { /* keep last frame */ }
    setTimeout(poll, 120);
  }
  poll();
}

init().catch((err) => {
  document.body.insertAdjacentHTML("beforeend", "<p style='padding:20px;color:#f07178'>Failed to load: " + err + "</p>");
});
