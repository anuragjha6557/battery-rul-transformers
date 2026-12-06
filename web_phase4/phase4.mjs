// Phase 4 browser engine (ADR-0025 option 2 + V2): the live field port (field.mjs, a copy of
// web/field.mjs) plus
//   * cell-relative features (src/battery_rul/tasks/samples.py: relativize),
//   * windows at every origin (build_samples, policy "all") for batched ONNX graphs
//     (scripts/export_onnx_phase4.py: hist (n, L, C+1), tab (n, 1) -> q (n, H, Q)),
//   * V2 coherence (src/battery_rul/serve/coherent_field.py: _predict_v2).
// Parity with Python: tests/web_phase4/test_phase4.mjs against tests/web_phase4/phase4_vectors.json.

import { cleanInputs, parseCSV, postprocess, useful, validateField } from "./field.mjs";

export { InputError, parseCSV, validateField } from "./field.mjs";

const NaNv = Number.NaN;
const MIN_CYCLES = 5; // TaskSpec.min_history: the first origin is the 5th cycle

function roundHalfEven(x) {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}
const median = (a) => {
  const s = [...a].sort((x, y) => x - y), m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};
const clipZ = (z, lim) => (Number.isNaN(z) ? 0 : Math.min(lim, Math.max(-lim, z)));

/** relativize: x - median of the cell's first min(c_j, N) valid values (c_j = valid count so far). */
export function relativize(x, n) {
  const first = [];
  for (let i = 0; i < x.length && first.length < n; i++) if (!Number.isNaN(x[i])) first.push(x[i]);
  const meds = first.map((_, i) => median(first.slice(0, i + 1)));
  const out = new Float64Array(x.length);
  let c = 0;
  for (let i = 0; i < x.length; i++) {
    if (!Number.isNaN(x[i])) c++;
    const k = Math.min(c, first.length);
    out[i] = k > 0 ? x[i] - meds[k - 1] : NaNv;
  }
  return out;
}

/** apply_prepared with the relative step (scaleChannels of field.mjs + relativize). */
export function scaleChannelsRel(meta, cleaned, cycleIdx) {
  const n = cycleIdx.length, cfg = meta.cleaning, rel = meta.relative;
  return meta.channels.map((ch, k) => {
    let x;
    if (ch === "cycle_count") x = Float64Array.from(cycleIdx, (v) => Math.log1p(v));
    else if (ch === "log_rest_s") {
      const r = cleaned.get("rest_before_s");
      x = Float64Array.from({ length: n }, (_, i) => (r && !Number.isNaN(r[i]) ? Math.log1p(Math.max(r[i], 0)) : NaNv));
    } else if (ch === "skipped_cv") {
      const cv = cleaned.get("cv_time_s");
      x = Float64Array.from({ length: n }, (_, i) => (!cv || Number.isNaN(cv[i]) ? NaNv : cv[i] < cfg.skipped_cv_s ? 1 : 0));
    } else x = cleaned.has(ch) ? Float64Array.from(cleaned.get(ch)) : new Float64Array(n).fill(NaNv);
    let last = NaNv;
    for (let i = 0; i < n; i++) {
      if (Number.isNaN(x[i])) x[i] = last; else last = x[i];
    }
    if (rel && !rel.exclude.includes(ch)) x = relativize(x, rel.baseline_n);
    const mu = meta.scaler.mean[k], sc = meta.scaler.scale[k];
    for (let i = 0; i < n; i++) x[i] = clipZ((x[i] - mu) / sc, cfg.clip_z);
    return x;
  });
}

/** Windows at every origin (rows MIN_CYCLES-1 .. n-1): hist (m*L*W) and tab (m), m origins. */
export function windowsAll(scaled, L, cycleIdx) {
  const C = scaled.length, n = scaled[0].length, W = C + 1;
  const first = Math.min(MIN_CYCLES - 1, n - 1), m = n - first;
  const hist = new Float32Array(m * L * W), tab = new Float32Array(m);
  for (let o = 0; o < m; o++) {
    const end = first + o;
    tab[o] = Math.log1p(cycleIdx[end]);
    for (let j = 0; j < L; j++) {
      const i = end - L + 1 + j;
      if (i < 0) continue;
      const base = (o * L + j) * W;
      for (let c = 0; c < C; c++) hist[base + c] = scaled[c][i];
      hist[base + C] = 1;
    }
  }
  return { hist, tab, origins: cycleIdx.slice(first), m };
}

export function prepareAll(meta, frame) {
  const { cols, counts } = cleanInputs(frame, meta.cleaning);
  const scaled = scaleChannelsRel(meta, cols, frame.cycle_idx);
  const win = {};
  for (const t of Object.keys(meta.tasks)) win[t] = windowsAll(scaled, meta.tasks[t].lookback, frame.cycle_idx);
  return { scaled, win, counts, scaledLast: scaled.map((x) => x[frame.n - 1]), lastCycle: frame.cycle_idx[frame.n - 1] };
}

// ---------------------------------------------------------------- V2 helpers (serve/coherence.py)
export function ema(x, a) {
  const out = new Float64Array(x.length);
  let prev = NaNv;
  for (let i = 0; i < x.length; i++) {
    if (Number.isNaN(prev)) prev = x[i];
    else if (!Number.isNaN(x[i])) prev = a * x[i] + (1 - a) * prev;
    out[i] = prev;
  }
  return out;
}
const levelIdx = (levels, p) => {
  let b = 0;
  for (let i = 1; i < levels.length; i++) if (Math.abs(levels[i] - p) < Math.abs(levels[b] - p)) b = i;
  return b;
};

/** q: {soh, forecast, rul} Float32Array(m*H*Q) for every origin. Returns {raw, coherent}. */
export function postprocessPhase4(meta, frame, prep, q, pathPoints = 16) {
  const T = meta.tasks, st = meta.coherence, cq = st.cqr_correction;
  const m = prep.win.soh.m, origins = prep.win.soh.origins;
  const Q = (t) => T[t].quantiles.length, H = (t) => T[t].horizons.length;
  const at = (t, o, j, k) => q[t][(o * H(t) + j) * Q(t) + k];
  const mid = (t) => T[t].quantiles.indexOf(0.5);
  const lohi = (t) => [levelIdx(T[t].quantiles, T[t].alpha / 2), levelIdx(T[t].quantiles, 1 - T[t].alpha / 2)];

  // raw: the live postprocess at the last origin + the raw SOH path (FieldPredictor.soh_path)
  const last = (t) => q[t].subarray((m - 1) * H(t) * Q(t), m * H(t) * Q(t));
  const raw = postprocess(meta, frame, { counts: prep.counts, scaledLast: prep.scaledLast, lastCycle: prep.lastCycle },
    { soh: last("soh"), forecast: last("forecast"), rul: last("rul") });
  const [sl, sh] = lohi("soh"), cs = T.soh.cqr_correction["0"];
  const n = frame.n, start = Math.min(n, Math.max(MIN_CYCLES, 10));
  const ks = [...new Set(Array.from({ length: pathPoints }, (_, i) => roundHalfEven(start + ((n - start) * i) / Math.max(pathPoints - 1, 1))))];
  raw.soh_path = ks.map((k) => {
    const o = k - 1 - (n - m);
    let lo = at("soh", o, 0, sl) - cs, hi = at("soh", o, 0, sh) + cs;
    [lo, hi] = [Math.min(lo, hi), Math.max(lo, hi)];
    return { cycle: origins[o], soh: at("soh", o, 0, mid("soh")), lo: Math.max(lo, 0), hi };
  });

  // V2
  const x = Float64Array.from({ length: m }, (_, o) => at("soh", o, 0, mid("soh")));
  const s = ema(x, st.alpha_soh), c = cq.soh["0"];
  const aLo = Float64Array.from({ length: m }, (_, o) => Math.max(at("soh", o, 0, sl) + (s[o] - x[o]) - c, 0));
  const aHi = Float64Array.from({ length: m }, (_, o) => at("soh", o, 0, sh) + (s[o] - x[o]) + c);
  const hz = T.forecast.horizons, tau = st.tau === null || st.tau === undefined ? Infinity : st.tau;
  const f = hz.map((_, j) => at("forecast", m - 1, j, mid("forecast")));
  const g = (f[1] - f[0]) / (hz[1] - hz[0]), off = s[m - 1] - f[0] + g * hz[0];
  const [fl, fh] = lohi("forecast"), lastCycle = prep.lastCycle;
  const forecast = hz.map((h, j) => {
    const w = Number.isFinite(tau) ? Math.exp(-(h - hz[0]) / tau) : 1, o = off * w, cj = cq.forecast[String(h)];
    const p = f[j] + o, lo = at("forecast", m - 1, j, fl) + o - cj, hi = at("forecast", m - 1, j, fh) + o + cj;
    return { horizon: h, cycle: lastCycle + h, soh: p, lo: Math.max(lo, 0), hi, useful: useful(meta, lo, hi, p) };
  });
  const head = Float64Array.from({ length: m }, (_, o) => at("rul", o, 0, mid("rul")));
  const eol = ema(Float64Array.from({ length: m }, (_, o) => origins[o] + head[o]), st.alpha_eol);
  const sLast = s[m - 1];
  let rpt = sLast < meta.theta ? 0 : Math.max(eol[m - 1] - origins[m - 1], 0);
  const d = rpt - head[m - 1], [rl, rh] = lohi("rul"), cr = cq.rul["0"];
  const rLo = Math.max(at("rul", m - 1, 0, rl) + d - cr, 0), rHi = Math.max(at("rul", m - 1, 0, rh) + d + cr, rLo);
  rpt = Math.min(Math.max(rpt, rLo), rHi);
  const pts = [...new Set(Array.from({ length: pathPoints }, (_, i) => roundHalfEven(((m - 1) * i) / Math.max(pathPoints - 1, 1))))];
  const coherent = {
    protocol: raw.protocol, n_cycles: raw.n_cycles, last_cycle: raw.last_cycle, coverage: raw.coverage,
    cleaning: raw.cleaning, ood: raw.ood, heldout: raw.heldout, model: raw.model,
    soh_now: { soh: sLast, lo: aLo[m - 1], hi: aHi[m - 1], useful: useful(meta, aLo[m - 1], aHi[m - 1], sLast) },
    forecast,
    rul: { cycles: rpt, lo: rLo, hi: rHi, eol_cycle: lastCycle + rpt, threshold_soh: meta.theta, already_below_threshold: sLast < meta.theta },
    soh_path: pts.map((o) => ({ cycle: origins[o], soh: s[o], lo: aLo[o], hi: aHi[o] })),
    method: { adr: "ADR-0025 V2", alpha_soh: st.alpha_soh, tau: st.tau ?? null, alpha_eol: st.alpha_eol, intervals: "CQR re-calibrated on inner validation" },
  };
  return { raw, coherent };
}

/** Full pipeline: `inferBatch(task, hist, tab, m) -> Promise<Float32Array(m*H*Q)>`. */
export async function predictPhase4(meta, text, inferBatch) {
  const table = parseCSV(text);
  const frame = validateField(table, meta);
  const prep = prepareAll(meta, frame);
  const q = {};
  for (const t of Object.keys(meta.tasks)) q[t] = await inferBatch(t, prep.win[t].hist, prep.win[t].tab, prep.win[t].m);
  return { table, frame, prep, q, ...postprocessPhase4(meta, frame, prep, q) };
}
