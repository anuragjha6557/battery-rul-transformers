// Parity test: web_phase4/phase4.mjs vs the Python Phase 4 serving path (CoherentFieldPredictor,
// V2, cell-relative features). Vectors: scripts/export_onnx_phase4.py. The ONNX outputs for
// every origin are taken from the vectors (no ONNX runtime in node).
// Run: node tests/web_phase4/test_phase4.mjs
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { parseCSV, postprocessPhase4, prepareAll, validateField } from "../../web_phase4/phase4.mjs";

const here = new URL(".", import.meta.url).pathname;
const vectors = JSON.parse(readFileSync(`${here}phase4_vectors.json`, "utf8"));
const metas = Object.fromEntries(
  ["nasa", "calce", "toyota"].map((p) => [p, JSON.parse(readFileSync(`${here}meta_${p}.json`, "utf8"))]),
);
const near = (a, b, tol, what) => assert.ok(Math.abs(a - b) <= tol * Math.max(1, Math.abs(b)), `${what}: ${a} vs ${b}`);
const flat = (a) => (Array.isArray(a) ? a.flat(Infinity) : a);

let n = 0;
for (const v of vectors) {
  const meta = metas[v.protocol];
  const frame = validateField(parseCSV(v.csv), meta);
  const prep = prepareAll(meta, frame);
  // scaled channels (relative features included), every row
  v.scaled.forEach((row, i) => row.forEach((val, c) => near(prep.scaled[c][i], val, 1e-6, `${v.name} scaled[${i}][${c}]`)));
  for (const t of Object.keys(meta.tasks)) assert.deepEqual(Array.from(prep.win[t].origins), v.origins[t], `${v.name} ${t} origins`);
  // last forecast window and tab
  const w = prep.win.forecast, L = meta.tasks.forecast.lookback, W = meta.channels.length + 1;
  const lastWin = w.hist.subarray((w.m - 1) * L * W, w.m * L * W);
  flat(v.hist_last_forecast).forEach((val, i) => near(lastWin[i], val, 1e-5, `${v.name} last window[${i}]`));
  near(w.tab[w.m - 1], flat(v.tab_last)[0], 1e-6, `${v.name} tab`);

  const q = Object.fromEntries(Object.keys(meta.tasks).map((t) => [t, Float32Array.from(flat(v.q_all[t]))]));
  const { raw, coherent } = postprocessPhase4(meta, frame, prep, q);
  for (const [name, js, py] of [["raw", raw, v.raw], ["coherent", coherent, v.coherent]]) {
    for (const k of ["soh", "lo", "hi"]) near(js.soh_now[k], py.soh_now[k], 1e-5, `${v.name} ${name} soh_now.${k}`);
    assert.equal(js.soh_now.useful, py.soh_now.useful, `${v.name} ${name} useful`);
    js.forecast.forEach((f, j) => {
      for (const k of ["soh", "lo", "hi"]) near(f[k], py.forecast[j][k], 1e-5, `${v.name} ${name} forecast[${j}].${k}`);
      assert.equal(f.cycle, py.forecast[j].cycle);
    });
    for (const k of ["cycles", "lo", "hi", "eol_cycle"]) near(js.rul[k], py.rul[k], 1e-4, `${v.name} ${name} rul.${k}`);
    assert.equal(js.rul.already_below_threshold, py.rul.already_below_threshold);
    assert.equal(js.soh_path.length, py.soh_path.length, `${v.name} ${name} path length`);
    js.soh_path.forEach((p, j) => {
      assert.equal(p.cycle, py.soh_path[j].cycle, `${v.name} ${name} path cycle`);
      for (const k of ["soh", "lo", "hi"]) near(p[k], py.soh_path[j][k], 1e-5, `${v.name} ${name} path[${j}].${k}`);
    });
    assert.deepEqual(js.cleaning, py.cleaning, `${v.name} cleaning`);
    assert.equal(js.ood.is_ood, py.ood.is_ood, `${v.name} ood`);
  }
  n++;
}
console.log(`ok: ${n} uploads match the Python Phase 4 path (relative features, raw and V2 outputs)`);
