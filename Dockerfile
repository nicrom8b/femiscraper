FROM python:3.13-slim AS base

# uv desde imagen oficial
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Layer de deps (cacheable)
COPY pyproject.toml uv.lock* ./

# batch: scrape, classify, sample, stats — sin dependencias ML (sentence-transformers/torch)
FROM base AS batch
RUN uv sync --frozen --no-dev

COPY femiscraper ./femiscraper
COPY alembic.ini ./
COPY alembic ./alembic

ENTRYPOINT ["uv", "run"]
CMD ["python", "-m", "femiscraper.main", "--help"]

# serve: embed, search, mcp-serve — incluye el extra ml
FROM base AS serve
RUN uv sync --frozen --no-dev --extra ml

COPY femiscraper ./femiscraper
COPY alembic.ini ./
COPY alembic ./alembic

ENTRYPOINT ["uv", "run"]
CMD ["python", "-m", "femiscraper.main", "--help"]
