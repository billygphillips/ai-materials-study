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
# The engine and the study files the configs point to (paths are relative to /app).
COPY engine ./engine
COPY config ./config
COPY materials ./materials
COPY aids ./aids

RUN useradd --system --uid 1000 --no-create-home app
USER app

EXPOSE 8000
# Apply migrations, then serve. exec makes uvicorn PID 1 so it receives stop signals.
# --no-access-log: no per-request log lines, so client IP addresses are not written by the app.
# --proxy-headers makes uvicorn use X-Forwarded-For for the client address, but only when the
# request comes from an address in FORWARDED_ALLOW_IPS (default: this machine only). The
# start rate limit is per client address, so behind a proxy it needs this.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --no-access-log --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
