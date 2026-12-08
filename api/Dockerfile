# Build from the repo root: docker build -f api/Dockerfile .
# Reused for the Render deploy, so it listens on $PORT and reads GIT_COMMIT from the environment.
FROM python:3.12-slim

# Same uv version as CI (.github/workflows/ci.yml).
COPY --from=ghcr.io/astral-sh/uv:0.10.7 /uv /usr/local/bin/uv

# UV_PYTHON_DOWNLOADS=never: use the image's Python, never download another one.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Dependencies first: this layer is cached until pyproject.toml or uv.lock change.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

# App code and migration config change often, so they come last.
COPY alembic.ini ./
COPY api ./api
# The engine, the analysis (the dashboard routes import it) and the study files the configs
# point to (paths are relative to /app). Every package api/ imports must be copied here; the
# `docker` CI job starts the image to catch a missing one.
COPY engine ./engine
COPY analysis ./analysis
# The scripted bots and the demo dataset builder, which the API runs at startup (api/demo_dataset.py).
COPY agents ./agents
COPY config ./config
COPY materials ./materials
COPY aids ./aids

RUN useradd --system --uid 1000 --no-create-home app
# Render mounts secret files (the participant allowlist file) at /etc/secrets with group 1000
# access (https://render.com/docs/docker-secrets): put the app user in that group.
RUN (getent group 1000 >/dev/null || groupadd --gid 1000 secrets) && usermod -a -G 1000 app
USER app

EXPOSE 8000
# Wait for the database (up to DB_WAIT_SECONDS, with a clear log line), apply migrations, then serve. exec makes uvicorn PID 1 so it receives stop signals.
# --no-access-log: no per-request log lines, so client IP addresses are not written by the app.
# --no-proxy-headers: uvicorn must not rewrite the client address from X-Forwarded-For itself
# (with FORWARDED_ALLOW_IPS=* it would take the left-most, client-supplied entry). The app finds
# the client address in api/clientip.py, per CLIENT_IP_MODE (default: the socket peer).
CMD ["sh", "-c", "python -m api.prestart && exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers --no-access-log"]
