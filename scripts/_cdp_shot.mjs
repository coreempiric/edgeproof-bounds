// node _cdp_shot.mjs <port> <out.png> <url> <height> [waitMs]
import fs from "node:fs";
const [port, out, url, height, waitMs = "400"] = process.argv.slice(2);
const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(t.webSocketDebuggerUrl);
let id = 0; const pend = new Map();
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); } };
await new Promise((r) => (ws.onopen = r));
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: +height, deviceScaleFactor: 1, mobile: false });
await send("Page.enable");
await send("Page.navigate", { url });
await new Promise((r) => setTimeout(r, +waitMs));
const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
if (!shot.result) { console.error(JSON.stringify(shot)); process.exit(1); }
fs.writeFileSync(out, Buffer.from(shot.result.data, "base64"));
await fetch(`http://127.0.0.1:${port}/json/close/${t.id}`);
process.exit(0);
