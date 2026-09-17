# Multi-stage backend image: same artifact for api (default) and worker.
# Assumes package layout under /app with entry `app.main:app` (玄武 T0.1).
# Build context: ./backend

ARG PYTHON_VERSION=3.12

# -----------------------------------------------------------------------------
# Stage: deps — install project dependencies with uv
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS deps

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && curl -LsSf https://astral.sh/uv/install.sh | sh

ENV PATH="/root/.local/bin:${PATH}"

COPY pyproject.toml README.md ./
COPY uv.lock ./
COPY app ./app
# Alembic for Path B migrate (MVP-5.1 W3)
COPY alembic.ini ./
COPY alembic ./alembic

RUN uv sync --frozen --no-dev

# -----------------------------------------------------------------------------
# Stage: runtime — application code + virtualenv
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:${PATH}" \
    APP_ENV=local

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

COPY --from=deps /app/.venv /app/.venv
COPY --from=deps /app/app /app/app
COPY --from=deps /app/pyproject.toml /app/README.md /app/
COPY --from=deps /app/alembic.ini /app/alembic.ini
COPY --from=deps /app/alembic /app/alembic

RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 3001

# Default: API process. Override in compose for worker:
#   command: ["python", "-m", "app.workers.runner"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3001"]
