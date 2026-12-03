# Target Backend Container Template for DARBI (Current runtime + Phase 5 FastAPI ASGI readiness)
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Create unprivileged service user
RUN addgroup --system darbi && adduser --system --ingroup darbi darbi

# Optional target FastAPI/Postgres/Redis stack (Phase 4-5) alongside current stdlib server
# COPY requirements.txt /app/
# RUN pip install -r /app/requirements.txt

COPY darbi_server /app/darbi_server
COPY web_preview /app/web_preview
COPY scripts /app/scripts

RUN mkdir -p /app/data /app/backups && chown -R darbi:darbi /app

USER darbi

EXPOSE 8085

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8085/api/v1/health', timeout=2)"

# Current Phase 2 runtime command (Phase 5 switches to uvicorn darbi_api.app.main:app)
CMD ["python", "-m", "darbi_server", "--host", "0.0.0.0", "--port", "8085", "--db", "/app/data/darbi.db"]
