# Slim Python image with only the app and its pinned dependencies, running as a non-root user.
# Base images are pinned by digest; bump them deliberately (tags noted for readability).
#
# The same image runs anywhere (docker run, CI smoke test) and on AWS Lambda: Lambda starts the
# Web Adapter extension, which forwards each invocation to gunicorn as a normal HTTP request.

# python:3.13-slim
FROM python@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

# public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter@sha256:17cfd08eff1dfea3f6a9a1e9c65fdac80aa4919b6085e746615530f43f57d2f1 /lambda-adapter /opt/extensions/lambda-adapter

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080 \
    WEB_CONCURRENCY=2 \
    AWS_LWA_READINESS_CHECK_PATH=/healthz

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py languages.py ./
COPY templates ./templates
COPY static ./static

RUN useradd --system --uid 10001 --no-create-home app
USER 10001

EXPOSE 8080
# Workers come from WEB_CONCURRENCY (Lambda sets 1: it sends one request at a time per instance).
# Threads help elsewhere because calls to Translate/Polly are I/O-bound.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT} --threads 4 --timeout 30 app:app"]
