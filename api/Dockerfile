FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-dev

COPY src ./src
COPY alembic.ini ./
COPY migrations ./migrations
RUN uv sync --locked --no-dev

FROM python:3.12-slim
RUN useradd --create-home --uid 1000 caliper
WORKDIR /app
COPY --from=builder --chown=caliper:caliper /app /app
ENV PATH="/app/.venv/bin:$PATH"
USER caliper

EXPOSE 8000
CMD ["uvicorn", "caliper.main:app", "--host", "0.0.0.0", "--port", "8000"]
