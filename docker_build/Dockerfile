# Slim Python image with only the app and its pinned dependencies, running as a non-root user.
# The base image is pinned by digest; bump it deliberately (tag noted for readability).

# python:3.13-slim
FROM python@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py languages.py ./
COPY templates ./templates
COPY static ./static

RUN useradd --system --uid 10001 --no-create-home app
USER 10001

EXPOSE 8080
# 2 workers x 4 threads; calls to Translate/Polly are I/O-bound.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT} --workers 2 --threads 4 --timeout 30 app:app"]
