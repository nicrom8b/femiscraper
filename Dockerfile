FROM python:3.13-slim AS base

# uv desde imagen oficial
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Layer de deps (cacheable)
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev

# Código
COPY femiscraper ./femiscraper
COPY alembic.ini ./
COPY alembic ./alembic

ENTRYPOINT ["uv", "run"]
CMD ["python", "-m", "femiscraper.main", "--help"]
