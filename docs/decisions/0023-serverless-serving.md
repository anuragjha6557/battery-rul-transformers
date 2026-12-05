# ADR-0023: Serverless HTTP serving on AWS (Lambda container + Function URL)

- **Status:** Accepted and live (2026-12-05): https://clg3fsjwjjke4xbjmcutnzlhqe0zzzlr.lambda-url.us-east-2.on.aws (us-east-2). The deploy's smoke test matched 9/9 parity vectors against the live URL.
- **Context:**
  - An external senior-interviewer review (Gemini, December 2026) found that the project had no production serving layer: no container, no HTTP API, no request logging or drift signal. It also found that PyTorch-vs-ONNX parity was checked only by the export script, not in CI.
  - The public demo (ADR-0015, ADR-0022) runs entirely in the browser. That proves the models work, but not that they can be served to another system.
  - Owner constraints:
    - AWS, at no cost (a zero-spend budget);
    - nothing installed locally;
    - field models only;
    - no training runs.

## Options
| Option | Idle cost | Notes |
|---|---|---|
| **A. Lambda container image + Function URL** (chosen) | $0 compute | Scales to zero. Function URLs are free (no API Gateway). Always-free tier: 1 M requests and 400k GB-s per month. Cold start a few seconds. |
| B. SageMaker Serverless Inference | $0 compute | Slower cold starts (15–30 s), and the free trial is 2 months. Model Registry/Pipelines would add infrastructure but no evidence for a 3-model portfolio. |
| C. App Runner / ECS | ~$5–10/month | No scale-to-zero. App Runner is closed to new customers. |
| D. SageMaker real-time endpoint | ≥ $36/month | Always on. |

**Model runtime:**
- **ONNX Runtime (chosen):** the image needs no torch.
- **torch:** the image would be ~1 GB larger, with slower cold starts.

## Decision
- **Predictor:** `battery_rul.serve.field.OnnxFieldPredictor`.
  - It serves the exported field graphs (`scripts/export_onnx_field.py`, the same files as the browser demo).
  - It inherits every other step from `FieldPredictor`: validation, ADR-0018 cleaning, training scaler, windows, CQR, OOD and the output JSON. Only running the network differs.
  - The export code moved to `battery_rul.serve.onnx_field`, with torch imported lazily (OpenMP isolation).
- **HTTP API:** `battery_rul.serve.api` (FastAPI, Mangum handler).
  - Routes: `GET /health`, `GET /protocols`, `POST /predict/{protocol}` (JSON rows or CSV).
  - **Try without data (amendment 2, 2026-12-05):** `GET /examples` and `GET /try/{protocol}?cell=…&cycles=…` run the model on the 8 bundled held-out demo cells (1.2 MB of CSV in the image), and `/` redirects to the interactive `/docs` page. The README badges link straight to these, so anyone can see a real prediction from a browser. **Amendment 3:** `/` now opens `/dashboard`, a self-contained HTML page (no external scripts) with KPI tiles, an SOH chart (estimate history from `FieldPredictor.soh_path`, which equals predicting on each prefix exactly, forecast, predicted end of life, lab-measured reference) and the input signals, plus JSON/CSV downloads. `/try` and `/predict` accept `trajectory=N` to return the chart data.
  - Errors: 400 invalid input, 404 unknown protocol, 413 too large, 503 model missing.
- **Stateless contract:**
  - The caller sends the recent history: at least the lookback, i.e. 32–128 cycles.
  - A feature store (the review's suggestion) would hold that window server-side. With no fleet behind the API, it would add infrastructure and state without adding evidence.
- **Container:** `serving/Dockerfile` on `public.ecr.aws/lambda/python:3.12`.
  - Installs numpy, pandas, onnxruntime, fastapi and mangum, plus the package with `--no-deps`.
  - The build imports the API with torch blocked.
- **Models:**
  - Not baked into the image. The deploy workflow fetches the bundle from the public HF Space at a pinned revision (`serving/models_revision.txt`) and syncs it to `s3://<bucket>/models/field/<git-sha>/`.
  - The function copies that prefix to `/tmp` at cold start. Image and model versions are both tied to the git SHA.
- **Infrastructure:** `infra/template.yaml` (SAM transform, deployed with `aws cloudformation deploy`).
  - Lambda: 2048 MB, 30 s timeout, **reserved concurrency 2**, a hard cap on the cost of abuse of the public URL.
  - Public Function URL (`AuthType NONE`, CORS).
  - Logs kept 7 days.
  - 4 metric filters on the request log lines: requests, latency, OOD requests, 5xx.
  - 2 alarms: Lambda errors and 5xx.
- **Bootstrap:** `infra/bootstrap.yaml` creates:
  - a GitHub OIDC deploy role, trusted only for `main` of this repository;
  - ECR (lifecycle: keep 2 images; repository policy for Lambda pulls);
  - a private, encrypted, versioned model bucket.

  No AWS keys are stored anywhere.
  - **Amendment 1 (2026-12-05), first deploy:** three fixes were needed. (a) OIDC subject format, below. (b) Lambda rejected the image pushed by GitHub's Docker builder, because provenance/SBOM attestations make it a multi-manifest index; the image is now built with `--provenance=false --sbom=false`. (c) No reserved concurrency by default (see Owner steps).
  - **OIDC subject:** GitHub now issues OIDC `sub` claims with immutable ids (`repo:anuragjha6557@67336336/battery-rul-transformers@1459190109:ref:refs/heads/main`). The first deploys failed with `Not authorized to perform sts:AssumeRoleWithWebIdentity`, because the trust policy expected the legacy `repo:owner/name:ref:...` form. The policy now accepts exactly those two strings. The ids are template parameters, so a re-created repository with the same name cannot deploy. The deploy workflow prints the token's claims (never the token) before the AWS login.
- **CI and deploy:**
  - The `container` CI job builds the image and runs `serving/contract_test.py` through the Lambda Runtime Interface Emulator. It checks all 9 committed parity vectors (`tests/web/field_vectors.json`), health, and a 400.
  - `deploy-aws.yml` is manual only: deploy, then a smoke test of the live URL; or delete.
- **Observability:**
  - One JSON line per request: protocol, status, n_cycles, latency, SOH/RUL, interval widths, usefulness, OOD flags.
  - **The uploaded signals are never logged.**
  - The OOD-request rate is the drift signal. Coverage drift cannot be monitored, because production has no ground-truth capacity. This is stated rather than implied.
- **INT8 quantisation is not adopted.** It cuts graph size 2.6–2.9× but does not reduce latency, and it moves predictions by up to 0.087 SOH (CALCE) and 14 % of RUL (Toyota) (Evidence).
- **Lab-mode parity is unchanged:** checked at export time and by the JS vectors in CI.

**New dependencies:**
- `serve` extra: fastapi, mangum, onnxruntime (fastapi was already installed via gradio).
- Dev: httpx, for FastAPI's TestClient.

## Evidence
- **Parity.** `tests/unit/test_onnx_parity.py` exports a 2-epoch synthetic model and requires `OnnxFieldPredictor.predict` to equal the torch `FieldPredictor.predict` within 1e-5, and the serving path to import without torch.
  - On the real deployed models, every demo upload and three history lengths agree to a max relative difference of 1.7e-6.
  - Re-running the export after the refactor reproduced `tests/web/field_vectors.json` byte-identically, and the HF Space bundle is byte-identical to the local export.
- **HTTP contract.** `tests/unit/test_serving_api.py` covers health, protocols, JSON/CSV predict equal to the predictor, 400/404/413/503, log lines without raw data, and a Function-URL event through the Lambda handler.
  - Locally (uvicorn, real models), `serving/contract_test.py` matches 9/9 vectors.
- **Serving cost** (`reports/tables/serving_benchmark.md`; one thread, full `predict` on the demo uploads):
  - p50 is 24–32 ms for torch, ONNX FP32 and INT8 alike. **The three ONNX graphs take ~2 ms of that; pandas pre-processing dominates.**
  - The ONNX win is therefore deployment footprint and cold start (no torch import), not request latency.
  - ONNX deviation from torch is ≤ 9.1e-7; INT8 deviation is 5e-3 (NASA), 8.7e-2 (CALCE) and 1.4e-1 (Toyota).
- **Templates:** `cfn-lint` reports no findings on both templates.

## Owner steps (one time, outward-facing)
1. Billing → Budgets → **Zero spend budget** (email alert at the first $0.01; an alert, not a cap).
2. CloudFormation → Create stack → upload `infra/bootstrap.yaml`, in the region you will use. Set `CreateOidcProvider=false` if the account already has the GitHub identity provider.
3. GitHub → Settings → Secrets and variables → Actions:
   - secret `AWS_ROLE_ARN`;
   - variables `AWS_REGION` and `MODEL_BUCKET` (from the stack Outputs).
4. Actions → **Deploy AWS** → Run workflow (branch `main`, action `deploy`).
   - The concurrency cap defaults to `none`: accounts whose total Lambda concurrency is 10 (new accounts, as here) cannot reserve any, and AWS rejects even 2 with "decreases account's UnreservedConcurrentExecution below its minimum value of [10]". There the account limit itself caps the function at 10 concurrent executions. Raise the account quota and pass `reserved_concurrency=2` to get the tighter cap.

## Consequences and costs
- **Within the always-free tier:** Lambda, the Function URL, CloudWatch Logs (7-day retention), 4 custom metrics and 2 alarms.
- **Storage:**
  - ECR holds ≤ 2 images (~0.2–0.3 GB compressed); S3 holds ≤ 30 MB per model version.
  - Outside the 12-month free tier this is a few cents a month, so the zero-spend budget may email about cents.
  - Teardown: run the workflow with `delete`, then delete the bootstrap stack. ECR empties on delete; empty the bucket first.
- **Deploy workflow and IAM policy:** exercised by the first deploys (create and update of the app stack); no IAM permission was missing. A warm request takes ~80–100 ms server-side at 2048 MB, plus a ~6.6 s cold start (S3 model sync + ONNX load).
- **Not covered:** authentication and rate limiting beyond the concurrency cap, canary rollout, a model registry, and online coverage monitoring.
