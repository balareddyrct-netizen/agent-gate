# Stage 1: Build React Monochrome UI
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: Build Python Wheel & Runtime Image
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    AGENTGATE_UI_HOST=0.0.0.0 \
    AGENTGATE_UI_PORT=8420

RUN groupadd --gid 10001 agentgate \
    && useradd --uid 10001 --gid agentgate --shell /usr/sbin/nologin --create-home agentgate

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
COPY examples/ ./examples/
COPY --from=frontend-builder /app/src/agentgate/ui/static ./src/agentgate/ui/static

RUN pip install --upgrade pip \
    && pip install --no-cache-dir ".[postgres]" \
    && chown -R agentgate:agentgate /app

WORKDIR /workspace
COPY examples/ /workspace/examples/
RUN chown -R agentgate:agentgate /workspace

USER agentgate

EXPOSE 8420

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8420/api/health', timeout=3)"

ENTRYPOINT ["agentgate"]
CMD ["ui", "--host", "0.0.0.0", "--port", "8420", "--no-open"]
