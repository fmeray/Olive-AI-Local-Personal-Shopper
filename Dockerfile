FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=production

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 olive

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=olive:olive . .
RUN sh scripts/fetch_vendor.sh
RUN mkdir -p /app/data && chown olive:olive /app/data

USER olive
EXPOSE 8000
VOLUME ["/app/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
    CMD curl -fsS http://localhost:8000/healthz || exit 1

# One worker: conversation memory and the rate limiter live in process memory.
# --proxy-headers so client IPs and https come from the TLS proxy in front.
CMD ["uvicorn", "olive.web.app:app", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
