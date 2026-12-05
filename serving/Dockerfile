# AWS Lambda container image for the field-model HTTP API (ADR-0023).
# Build from the repo root:  docker build -f serving/Dockerfile -t battery-rul-api .
# Models are not baked in: the function reads them from S3 (MODEL_URI) at cold start, or from a
# mounted directory (MODEL_DIR=/opt/models) in the CI contract test.
FROM public.ecr.aws/lambda/python:3.12

COPY serving/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

# The package itself, without its training dependencies (torch, lightgbm, mlflow, ...):
# the serving path imports only numpy, pandas, onnxruntime, fastapi and mangum.
COPY pyproject.toml README.md /tmp/pkg/
COPY src /tmp/pkg/src
RUN pip install --no-cache-dir --no-deps /tmp/pkg && rm -rf /tmp/pkg \
    && python -c "import sys; sys.modules['torch'] = None; import battery_rul.serve.api"

# Held-out demo cells for GET /try (1.2 MB of CSV, from scripts/make_field_examples.py).
COPY app/examples/field/ /opt/examples/

ENV MODEL_DIR=/opt/models \
    EXAMPLES_DIR=/opt/examples \
    MODEL_CACHE=/tmp/models \
    OMP_NUM_THREADS=1

CMD ["battery_rul.serve.api.handler"]
