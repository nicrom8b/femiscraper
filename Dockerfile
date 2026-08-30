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

# scheduler: docker:cli + tzdata — crond de BusyBox necesita el paquete tzdata
# para resolver zonas con nombre (America/Argentina/Jujuy); sin él, TZ= no
# tiene ningún efecto porque Alpine no trae /usr/share/zoneinfo por default.
FROM docker:cli AS scheduler
RUN apk add --no-cache tzdata

# serve: embed, search, mcp-serve, ingest — incluye el extra ml (embeddings)
# y el extra llm (capa 2: stage 'extraer' del ingest usa litellm/OpenCode Go)
FROM base AS serve
RUN uv sync --frozen --no-dev --extra ml --extra llm

COPY femiscraper ./femiscraper
COPY alembic.ini ./
COPY alembic ./alembic
COPY models ./models

ENTRYPOINT ["uv", "run"]
CMD ["python", "-m", "femiscraper.main", "--help"]
