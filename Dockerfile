# ---- 1. build the web app (React + TypeScript + Vite) --------------------------------------------
FROM node:22-slim AS web
WORKDIR /web
# Optional: a corporate / antivirus TLS-inspection root certificate for local builds (empty on Render).
ARG EXTRA_CA_CERT=""
COPY frontend/package.json frontend/package-lock.json ./
RUN if [ -n "$EXTRA_CA_CERT" ]; then printf '%s\n' "$EXTRA_CA_CERT" > /tmp/ca.pem; export NODE_EXTRA_CA_CERTS=/tmp/ca.pem; fi; \
    npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build   # -> /app/static/dist

# ---- 2. the API, serving the built app ------------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
ARG EXTRA_CA_CERT=""
COPY requirements.txt .
RUN if [ -n "$EXTRA_CA_CERT" ]; then printf '%s\n' "$EXTRA_CA_CERT" > /tmp/ca.pem; export PIP_CERT=/tmp/ca.pem; fi; \
    pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY --from=web /app/static/dist ./app/static/dist
# run as an unprivileged user (the app writes nothing to disk)
RUN useradd --create-home --uid 10001 maganty
USER maganty
EXPOSE 8000
# One worker: the deadline scheduler runs inside the app process (row locks also make a second worker safe).
# Render (and most hosts) pass the port in $PORT; locally it is 8000.
# --no-access-log: our own access log (app/logs.py) never writes query strings (stream tickets, reset tokens)
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=* --no-access-log"]
