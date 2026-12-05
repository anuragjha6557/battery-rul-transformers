# Interview notes

Defensible talking points, each with a pointer to the ADR or report that holds the evidence. Numbers are from this repo's generated tables, never from the source paper.

## The one-minute version
I rebuilt my own ITEC 2024 paper as a leakage-free benchmark on NASA, CALCE and Toyota/MIT-Stanford, without trying to match its numbers. The result is dataset-dependent: iTransformer leads in-distribution on Toyota, and a tuned LightGBM or ElasticNet matches it on 4-cell NASA/CALCE ([ADR-0014](decisions/0014-final-model-selection.md), [ADR-0008](decisions/0008-baseline-findings.md)). Phase 2 asks the harder question: what happens with only BMS-measurable inputs and no SOH history? There iTransformer is not the winner, and I report that ([ADR-0021](decisions/0021-itransformer-field-verdict.md)).

## 1. Leakage rules
- **Claim:** seven rules, each enforced by a unit test, and the tests were mutation-checked (PROTOCOL §4, `tests/test_leakage.py`, [ADR-0004](decisions/0004-evaluation-protocol.md)).
- **Example that matters:** discharge quantities of cycle k are near-copies of the target capacity at k. So SOH estimation may use only charge-side features of cycle k plus history before k. Tasks B and C use only cycles up to the origin.
- **Field setting:** a test corrupts every forbidden column of every cycle and checks that the inputs are bit-identical ([ADR-0018](decisions/0018-outlier-policy-and-field-inputs.md)).
- Scalers are fitted on training cells only. Absolute `cycle_idx` and cell id are never model inputs in the lab setting.
- **If pushed:** a green leakage suite is necessary, not sufficient. That is why the tests are mutated: break the rule on purpose and confirm the test fails.

## 2. The CALCE CV-skip artifact
- In 109 CALCE cycles (about 3 %) the charger's constant-voltage step ended after one sample. The next discharge delivers about 10.6 % less capacity and the cell returns to trend one cycle later ([ADR-0005](decisions/0005-eol-definition.md), [ADR-0017](decisions/0017-calce-artifact-cycles.md)).
- It also changes RUL labels. A naive EOL rule trips on a dip, so the EOL rule requires a masked and sustained crossing. The paper never mentions this.
- I tested "treat them as invalid measurements" as a pre-registered hypothesis. It was not adopted as the default (forecast gain, RUL loss), but artifact-free scoring was added.
- In the field setting the skip flag is a legitimate causal input (it comes from the charge), and the cycles are dropped as labels only ([ADR-0018](decisions/0018-outlier-policy-and-field-inputs.md)).

## 3. The shared NASA rig
- B0005, B0006 and B0007 share one rig and rest schedule, so their regeneration jumps co-occur at the same cycle index. Leave-one-cell-out on them is not independent ([ADR-0004](decisions/0004-evaluation-protocol.md)).
- I report B0018 as the one rig-independent fold, and I do not give absolute `cycle_idx` to models, so they cannot memorise rig-mates' regeneration cycles.
- With 4 cells I use cluster-bootstrap CIs and k-of-4 direction counts, not p-values. Real tests (Holm-corrected Wilcoxon) are used only on Toyota.

## 4. Equal-budget tuning
- Every model gets 50 TPE trials with Hyperband pruning, the same learning-rate range, the same parameter cap (250 k), early stopping and seeds. Search spaces are committed before the sweep ([ADR-0006](decisions/0006-equal-budget-tuning.md)).
- Tuning is on Toyota (41 training cells), not on 4 cells: tuning on 4 cells is winner's curse.
- The boundary-hit check paid off. It fired on learning rate and weight decay, and the range was widened for all models at once, never for one.
- **If pushed:** tuned on Toyota and applied to NASA/CALCE is a real limitation, stated in the ADR.

## 5. CQR and why it fails under shift
- Raw quantile heads under-cover (iTransformer 46 % on NASA at h = 50). Split-conformal CQR on held-out inner-fold cells fixes 30 of 40 conditions ([ADR-0011](decisions/0011-uq-method.md)).
- Conformal assumes exchangeability. Toyota test2 is a different batch (rest at 80 % SOC of 10 s instead of 61 s, CV time 348 s instead of 716 s; `reports/eda_field.md` §5), so the guarantee does not hold: field iTransformer covers 0.66 at h = 50 there.
- Accuracy and calibration under shift diverge: iTransformer is the most accurate on test2, LightGBM keeps 0.87 coverage.
- Coverage is also not usefulness. On NASA, intervals reach about 90 % coverage with a useful share near zero. So every interval table reports the useful share ([ADR-0019](decisions/0019-adaptive-intervals.md)). I tried adaptive (Mondrian, scaled) calibration; it did not narrow intervals without losing coverage.
- The demo says this on the page. Its OOD guard is weak: it flags only about 6 % of the shifted cycles, so the warning is fixed, not data-driven.

## 6. The lab to field gap
- Lab (SOH history): SOH RMSE 0.66 / 0.70 / 0.11 / 0.02 %SOH (CALCE, NASA, Toyota test1, test2; the lab reference quoted in ADR-0020). Field (iTransformer): 3.28 / 4.59 / 1.06 / 1.55.
- Field signals still beat age-only on Toyota and CALCE, so the information is real. Losing the SOH history multiplies the best SOH error by about 3× (CALCE), 6× (NASA), 8× (Toyota test1) and over 100× under the test2 shift ([ADR-0020](decisions/0020-field-benchmark.md), showcase field section).
- The honest message: published lab numbers with a capacity log say little about a BMS. Regeneration is visible in field signals when it happens but not forecastable at this error level.

## 7. The negative iTransformer verdict, and why it is a good result
- The rule was pre-registered before the final runs: best mean rank among learned models and at most one significant loss on Toyota test1. Mean rank was 2.33 against LSTM's 2.25, and competitors beat it in two of three tasks, so the verdict is **negative**.
- I state the borderline. If a competitor must win under both the CI rule and Holm-Wilcoxon, it reads mixed. I did not choose the reading after seeing the result ([ADR-0021](decisions/0021-itransformer-field-verdict.md)).
- I tested the paper's claims separately: many variates (chemistry-conditional), long lookbacks (not supported), known-future covariates as a token (not supported; -8.9 % against a +26 % bar), channel mixing vs independence (supported, beats PatchTST in 12 of 12).
- **Why it is good:** the project can say where the architecture helps (shift robustness on Toyota, NASA RUL) and where it does not, with the test that would have shown otherwise. I still deploy it for the field demo because the deploy criterion is robustness under shift, and I say that is a different criterion ([ADR-0022](decisions/0022-field-deployment.md)).

## 8. Serving: from a browser demo to an API
- The field models also run as an HTTP API: FastAPI in an AWS Lambda container behind a Function URL, scaling to zero ([ADR-0023](decisions/0023-serverless-serving.md)).
- **One code path.** The API uses `OnnxFieldPredictor`, which inherits validation, cleaning, scaling, windows, CQR and OOD from the training-path predictor. Only the network call differs. CI checks that the ONNX output equals PyTorch (1e-5), that the serving import works with torch blocked, and that the built image returns the committed parity vectors through the Lambda emulator.
- **Why ONNX:** footprint, not latency. A request takes ~30 ms on one thread, and the three graphs take ~2 ms of it; pandas pre-processing is the rest. Dropping torch makes the image much smaller and the cold start faster. INT8 was measured and rejected: it does not speed things up and moves SOH by up to 0.087 (`reports/tables/serving_benchmark.md`).
- **Why Lambda, not SageMaker:** zero idle cost, a free HTTPS URL, and a concurrency cap of 2 as an abuse guard. A model registry or feature store would be infrastructure without evidence for three small models. The API is stateless: the caller sends the last 32–128 cycles.
- **Monitoring:** one JSON log line per request (no uploaded data), turned into CloudWatch metrics for latency, OOD rate and errors. **If pushed:** coverage drift cannot be monitored, because production has no ground-truth capacity; the OOD rate is the proxy, and it is weak (it catches ~6 % of the Toyota test2 shift).
- **Deploys** run from GitHub Actions with OIDC, so no AWS keys are stored anywhere, and image and model versions are both tied to the git SHA.

## 9. Questions an external review raised
| Question | Answer | Where |
|---|---|---|
| Is "field" real fleet data? | No. It is the public lab datasets restricted to BMS-measurable inputs: a field-conditions stress test. Real fleets add partial cycles, variable C-rates and ambient swings that this does not cover | [ADR-0018](decisions/0018-outlier-policy-and-field-inputs.md) |
| Why does channel attention lose in the field? | With 4 cells (NASA/CALCE) nothing separates reliably. On LFP the charge window sits on a flat plateau, so extra variates add noise and shift. iTransformer still beats channel-independent PatchTST in 12/12 conditions; time-step LSTM and LightGBM tie it | [ADR-0020](decisions/0020-field-benchmark.md), [ADR-0021](decisions/0021-itransformer-field-verdict.md) |
| Does a global metric hide early-life failure? | Yes, so it is sliced. Lab iTransformer RUL MAE on Toyota test1 is 247 cycles early in life vs 30 late | [slices](../reports/tables/slices_lab.md) |
| Over-predicting RUL is the dangerous error. Do you measure it? | Yes: the optimistic rate per life stage. Near end of life 81–88 % of lab RUL predictions are optimistic on NASA, CALCE and Toyota test2 (field 58–81 %). I report it rather than tune it away. An asymmetric loss was not tested; Huber was, and failed its rule | [slices](../reports/tables/slices_field.md), [ADR-0013](decisions/0013-normalisation-and-loss.md) |
| Physics features (ΔQ(V), ICA)? | Tested and pre-registered: not adopted in the lab setting; field Q(V) variates help on CALCE only | [ADR-0009](decisions/0009-curve-features.md), [ADR-0020](decisions/0020-field-benchmark.md) |
| Lab-to-field transfer? | Toyota pre-training plus fine-tuning cuts NASA h50 error by 28 % and hurts CALCE; zero-shot fails | [ADR-0012](decisions/0012-toyota-transfer.md) |
| Does the demo just render cached JSON? | Upload mode runs the ONNX models live in the browser. The trajectory pages are precomputed comparisons (~1 MB JSON each), committed because the static Space serves them. That repo weight is a known trade-off; I did not rewrite git history to move them | [ADR-0015](decisions/0015-deployment.md) |

## 10. Resume bullets (every number is in this repo)
- Rebuilt my IEEE ITEC 2024 iTransformer battery-RUL paper as a leakage-free benchmark: 18 model configurations on NASA, CALCE and 124 Toyota cells, 3,620 runs with equal-budget Optuna tuning, 5 seeds, cluster-bootstrap CIs and Holm-corrected tests; 7 mutation-tested leakage rules and 23 decision records.
- Calibrated uncertainty with conformalized quantile regression (NASA h = 50 coverage 46 % to about 90 %; 30 of 40 conditions in 90 ± 5 %). Reported where it fails: 0.66 coverage under a batch shift, uninformative widths on 4-cell datasets, optimistic RUL near end of life.
- Tested the architecture's claims with only BMS-measurable inputs and reported a pre-registered negative verdict. Shipped per-protocol models as ONNX: an in-browser demo and a FastAPI / AWS Lambda container API, with CI parity tests against PyTorch (≤ 1e-5), OIDC deploys and CloudWatch metrics.

## 11. What I would do next
- **More cells.** NASA and CALCE have 4 cells each, so their conclusions are weak. Adding datasets is out of scope here by decision; the next step would be field data with real fleet protocols.
- **Shift-aware calibration.** The CQR failure on Toyota test2 is the clearest open problem. Candidates are calibrating on a held-out batch or using shift-aware (weighted) conformal methods. These are ideas, not tested here.
- **Protocol-invariant field signals,** so one model transfers across charging protocols instead of one per protocol.
- **Narrower intervals from better predictions.** Calibration tricks did not help (ADR-0019).

## Quick answers
| Question | Answer | Where |
|---|---|---|
| Why not reproduce the paper? | Owner decision: its numbers may be wrong; the paper supplies the idea | `CLAUDE.md`, [ADR-0014](decisions/0014-final-model-selection.md) |
| Why direct, not recursive, forecasting? | Recursive error compounds: 1.15-5.6x worse at h = 50 | [ADR-0010](decisions/0010-direct-vs-recursive.md) |
| Why is Toyota pre-training not the default? | Cuts NASA h = 50 error by 28 %, hurts CALCE | [ADR-0012](decisions/0012-toyota-transfer.md) |
| Why a static browser demo? | HF requires PRO for free-CPU Gradio Spaces; ONNX in the browser is free and private | [ADR-0015](decisions/0015-deployment.md) amendment 1 |
| Why one field model per protocol? | Voltage windows and batches differ; a pooled model hides it | [ADR-0022](decisions/0022-field-deployment.md) |
