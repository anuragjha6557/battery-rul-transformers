// Phase 4 Space engine: runs the live field model (live/<p>/, web/field.mjs port, batch-1 graphs)
// and the Phase 4 model (phase4/<p>/, iTransformer + cell-relative features + V2, batched graphs)
// in the browser, and returns the same response shape as the local Phase 4 API
// (src/battery_rul/serve/phase4_app.py): {raw: live model, coherent: Phase 4 V2, ...}.
/* global ort */
import { parseCSV, predictField, prepare as prepareLive } from "./field.mjs";
import { predictPhase4 } from "./phase4.mjs";

const SIGNALS = [
  ["fld_win_dq_ah", "Charge in a fixed voltage window", "Ah"],
  ["cv_time_s", "Constant-voltage charge time", "s"],
  ["ir_ohm", "Internal resistance", "ohm"],
  ["fld_relax_v1", "Relaxation voltage after rest", "V"],
  ["fld_relax_dv", "Relaxation voltage drop", "V"],
  ["fld_r_dc", "Pulse resistance", "ohm"],
  ["charge_temp_mean_c", "Mean charge temperature", "°C"],
  ["fld_chg_temp_mean_c", "Mean charge temperature", "°C"],
];
const MAXP = 400;
const cache = { meta: {}, sess: {}, csv: {} };

if (typeof ort !== "undefined") ort.env.wasm.numThreads = 1;

async function json(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}
export const meta = (kind, p) => (cache.meta[`${kind}/${p}`] ??= json(`${kind}/${p}/field_serve_meta.json`));
const session = (kind, p, t) => (cache.sess[`${kind}/${p}/${t}`] ??= ort.InferenceSession.create(`${kind}/${p}/${t}.onnx`));

export async function examples() {
  return (await json("examples/field/demos.json")).map((d) => ({ ...d, cell: d.cell, n_cycles: d.n_cycles }));
}
export async function demoText(name) {
  if (!cache.csv[name]) {
    const r = await fetch(`examples/field/${name}.csv`);
    cache.csv[name] = await r.text();
  }
  return cache.csv[name];
}
export function head(text, n) {
  const lines = text.trim().split(/\r?\n/);
  return lines.slice(0, n + 1).join("\n") + "\n";
}

async function infer(kind, p, task, hist, tab, m) {
  const md = await meta(kind, p), L = md.tasks[task].lookback, W = md.channels.length + 1;
  const s = await session(kind, p, task);
  const out = await s.run({
    hist: new ort.Tensor("float32", hist, [m, L, W]),
    tab: new ort.Tensor("float32", tab, [m, 1]),
  });
  return out.q.data;
}

const decimate = (n) => (n <= MAXP ? [...Array(n).keys()] : [...new Set(Array.from({ length: MAXP }, (_, i) => Math.round(((n - 1) * i) / (MAXP - 1))))]);
function series(table, col) {
  const c = table.cols.get("cycle_idx"), v = table.cols.get(col);
  if (!c || !v) return [];
  const pts = [];
  for (let i = 0; i < table.n; i++) if (!Number.isNaN(c[i]) && !Number.isNaN(v[i])) pts.push([c[i], v[i]]);
  pts.sort((a, b) => a[0] - b[0]);
  return decimate(pts.length).map((i) => [pts[i][0], +pts[i][1].toFixed(6)]);
}
export function signals(table) {
  const out = [], seen = new Set();
  for (const [col, label, unit] of SIGNALS) {
    if (out.length >= 4 || seen.has(label)) continue;
    const pts = series(table, col);
    if (pts.length >= 2) { out.push({ column: col, label, unit, points: pts }); seen.add(label); }
  }
  return out;
}
export const measured = (text) => series(parseCSV(text), "soh_measured");

function roundHalfEven(x) {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

/** The live model's SOH estimate at up to 16 earlier points (FieldPredictor.soh_path). */
async function livePath(md, frame, p) {
  const t = md.tasks.soh, n = frame.n, start = Math.min(n, Math.max(5, 10));
  const ks = [...new Set(Array.from({ length: 16 }, (_, i) => roundHalfEven(start + ((n - start) * i) / 15)))];
  const Q = t.quantiles.length, mid = t.quantiles.indexOf(0.5);
  const li = t.quantiles.findIndex((v) => Math.abs(v - t.alpha / 2) < 1e-9), hi_ = t.quantiles.findIndex((v) => Math.abs(v - (1 - t.alpha / 2)) < 1e-9);
  const c = t.cqr_correction["0"], out = [];
  for (const k of ks) {
    const sub = { n: k, cycle_idx: frame.cycle_idx.slice(0, k), order: frame.order.slice(0, k), cols: new Map([...frame.cols].map(([key, v]) => [key, v.slice(0, k)])) };
    const prep = prepareLive(md, sub);
    const q = await infer("live", p, "soh", prep.hist.soh, prep.tab, 1);
    let lo = q[li] - c, hi = q[hi_] + c;
    [lo, hi] = [Math.min(lo, hi), Math.max(lo, hi)];
    out.push({ cycle: frame.cycle_idx[k - 1], soh: q[mid], lo: Math.max(lo, 0), hi });
    if (Q !== q.length) throw new Error("unexpected output shape");
  }
  return out;
}

/** Both models on one upload; `extra` (demo cells) carries the measured SOH for comparison. */
export async function run(p, text, extra = null, cellId = null) {
  const t0 = performance.now();
  const [ml, mp] = await Promise.all([meta("live", p), meta("phase4", p)]);
  const live = await predictField(ml, text, (task, hist, tab) => infer("live", p, task, hist, tab, 1));
  live.result.soh_path = await livePath(ml, live.frame, p);
  const p4 = await predictPhase4(mp, text, (task, hist, tab, m) => infer("phase4", p, task, hist, tab, m));
  const body = {
    cell_id: cellId,
    api_version: "phase4-static",
    latency_ms: Math.round(performance.now() - t0),
    signals: signals(live.table),
    raw: live.result,
    coherent: p4.coherent,
  };
  if (extra) body.example = extra;
  return body;
}
