# Phase 4 findings vs the deployed field model

Branch `phase-4-coherence`. Compared with the deployed field iTransformer (ADR-0022) on the same held-out cells. No new model was deployed. Details, tables and the pre-registered rule: [ADR-0024](decisions/0024-field-coherence.md).

## What the post-processing improves (coherent vs deployed)
iTransformer, mean over test cells and 5 seeds. Lower is better.

| | NASA | CALCE | Toyota test1 | Toyota test2 |
|---|---|---|---|---|
| SOH now, RMSE % SOH | 4.59 → **3.91** | 3.28 → **2.96** | 1.06 → **1.00** | 1.55 → 1.55 |
| Gap: estimate vs 1-cycle forecast (% SOH) | 2.83 → **0.31** | 1.75 → **0.15** | 0.67 → **0.05** | 0.93 → **0.04** |
| SOH jitter (% SOH per cycle) | 1.92 → **0.64** | 1.04 → **0.37** | 0.35 → **0.08** | 0.25 → **0.06** |
| RUL jitter (cycles per cycle) | 3.8 → **1.7** | 8.5 → **1.2** | 14.8 → **1.6** | 14.9 → **2.5** |
| Forecast h50 RMSE | 5.82 → 6.53 ✗ | 3.96 → **3.35** | 1.26 → 1.32 | 1.90 → **1.83** |
| RUL MAE (cycles) | 15.1 → 19.5 ✗ | 50.6 → 49.2 | 55.8 → 60.2 ✗ | 145.9 → 148.5 ✗ |

- **Benefit:** smoothing the SOH estimate (causal EMA, strength chosen on validation cells) lowers SOH error everywhere, and makes outputs 3–9× steadier with no loss of interval coverage.
- **Benefit:** anchoring the forecast at the estimate removes the jump the dashboard showed.
- **Weakness:** RUL read from the anchored forecast's 80 % crossing is worse than the RUL head. The NASA forecast also gets worse, because anchoring carries the estimate's error into it.
- **Verdict under the rule fixed before running: not adopted.** A variant that only smooths the RUL head's predicted end-of-life cycle slightly improves RUL everywhere (e.g. NASA 15.1 → 15.0, Toyota test1 55.8 → 55.3). It still needs its own pre-registered test.

## What the diagnostics revealed about the deployed model
**Weaknesses (new evidence):**
- **Incoherent by construction.** SOH now, forecast and RUL are three separate models. Their disagreement (0.67 % SOH on Toyota test1) is about 13× the real one-cycle change (0.05 %).
- **Noisiest model.** Its RUL moves about 15 cycles per cycle beyond the true change on Toyota, against about 2 for LSTM; its SOH estimate jitters about 9× more than LSTM's.
- **Data-hungry.** Toyota test1 SOH error is 2.25 / 1.63 / 1.10 % with 10 / 20 / 41 training cells. With 10–20 cells LightGBM (1.3 %) is clearly better.
- **Most error is slow and systematic,** not jitter: fast movement explains about 20 % of its SOH error (3 % on test2). Smoothing alone cannot close the gap.
- **The 3–5 % error on NASA and CALCE is a cell-to-cell problem.** The input signals are clean and track health almost perfectly within each cell (ρ ≈ 0.97–0.99), but 3 training cells cannot learn how that relationship differs between cells.

**Strengths (confirmed):**
- **Most robust to the batch shift.** It is the only model whose Toyota test2 error keeps falling with more training cells (2.09 → 1.59 % SOH); LightGBM gets worse (1.75 → 2.52 %).
- **It relies on the right physics.** The best Toyota signal is the relaxation voltage after rest: clean, consistent across cells (ρ = −1.00), and moved least by the shift. LightGBM's SHAP puts 39–45 % of its attribution there.
- **Calibration holds in-distribution** and is unchanged by smoothing.

## Corrections to earlier statements
- The real one-cycle SOH change on Toyota test1 is about 0.05 %, not 0.25 % (the first estimate included invalid targets). The review page still shows the old figure.
- A first version of the Stage B script dropped the last ~200 cycles of every Toyota cell. The fixed version reproduces the published benchmark numbers exactly.

## What this implies
1. **The limits are data and cross-cell variation, not architecture or noise.** More cells, more batches, and features relative to each cell's own baseline should matter more than a new model.
2. **Make the outputs coherent cheaply:** SOH smoothing plus the anchored forecast, with a smoothed RUL head instead of RUL-from-forecast. Pre-register this before testing.
3. **For the batch shift,** prefer shift-robust signals (relaxation voltage after rest) and calibration that is aware of the batch.

## Try it: standalone Phase 4 dashboard (local only)
This is a separate app (`battery_rul.serve.phase4_app`, page `serve/phase4_dashboard.html`); the live dashboard, API and Space are unchanged. It has the same features as the live dashboard:
- held-out demo cells and a history slider;
- CSV upload;
- the SOH chart against the lab-measured truth, the forecast table and the input signals;
- JSON/CSV downloads.

It adds a **Deployed (raw) / Phase 4 (coherent)** switch, and every tile shows the other view's value.
```bash
git checkout phase-4-coherence
uv run uvicorn battery_rul.serve.phase4_app:app --port 8766   # models from artifacts/web/field
# open http://localhost:8766/
```

## Follow-up: one joint model (ADR-0027, branch `phase-5-joint`)
One iTransformer for all three tasks, with the forecast anchored to its own SOH estimate. It is **not adopted**: 18 of 25 pre-registered conditions fail against option 2. Its raw outputs are less consistent (gap 0.46–3.5 vs 0.04–0.33) and less stable (RUL jitter up to 30 vs ≤ 3.1), and less accurate on most splits. Gains:
- Toyota test2 SOH now (1.39 vs 1.69);
- coverage closer to 90 % on the shifted batch;
- about a quarter of the compute.

Lesson: consistency between outputs is cheap; steadiness over time needs temporal smoothing.

### With equal tuning (ADR-0028)
Both the joint model and the per-task models were re-tuned on the field inputs, with the same 50-trial budget and protocol. The joint model still fails: 19 of 27 conditions; inner-CV score 1.31 (31 % worse than the tuned per-task models); tuned λ = 0.

Field tuning makes the per-task option 2 clearly better: Toyota test1 SOH 1.05 → 0.87, forecast 1.30 → 1.08, RUL 60 → 51; test2 SOH 1.69 → 1.30. Exceptions: NASA RUL (18.0 → 20.1) and CALCE SOH now (2.85 → 2.91). This is a candidate update for the preview (owner decision).
