# Multi-Stage Hardened Dockerfile for Agentic DevSecOps & SRE Copilot
# Author: Shruti Bawase

# ---- Stage 1: Builder ----
FROM python:3.13-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---- Stage 2: Runtime ----
FROM python:3.13-slim AS runtime

LABEL org.opencontainers.image.title="agentic-devsecops-copilot" \
      org.opencontainers.image.description="Autonomous SRE Copilot with MCP, Hybrid RAG, Zero-Trust LLMOps Gateway, and Swarm Consensus" \
      org.opencontainers.image.authors="Shruti Bawase <shrutibawase01@gmail.com>" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.source="https://github.com/shrutibawase/agentic-devsecops-copilot"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/app" \
    COPILOT_PORT="9095"

# Create non-root system user
RUN groupadd --gid 10001 copilot && \
    useradd --uid 10001 --gid copilot --shell /sbin/nologin --create-home copilot

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --chown=copilot:copilot . /app

USER 10001:10001

EXPOSE 9095

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9095/healthz', timeout=3)"

CMD ["python", "-c", "from observability.webhook_receiver import AlertIngestionController, serve_observability_http; from swarm.orchestrator import SwarmOrchestrator; import os; s = SwarmOrchestrator(); ctrl = AlertIngestionController(shared_secret=os.environ.get('WEBHOOK_SECRET'), incident_dispatcher=s.resolve_incident); serve_observability_http(ctrl, host='0.0.0.0', port=int(os.environ.get('COPILOT_PORT', '9095'))).serve_forever()"]
