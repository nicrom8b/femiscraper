## Why

La Fase F4 (vectorización y base semántica) del TF necesita persistir embeddings densos para habilitar búsqueda semántica que será consumida por F5 (RAG) y F6 (MCP). El plan original contemplaba ChromaDB como base vectorial separada, pero el spec maestro `vectorization.md` (2026-05-17) cambió la decisión a usar la extensión **pgvector** sobre el mismo Postgres 16 que ya está en uso, para mantener una sola base de datos, JOINs SQL nativos con filtros (`fuente`, `fecha`, `clasificacion`) y dev/prod parity.

El modelo actual (`femiscraper/storage/models.py:99-100`) todavía tiene los campos placeholder del plan original (`chroma_id`, `embeddings_ok`) que ya no aplican. Sin esta migración no podemos avanzar con F4.

Este change implementa **solo el slice de schema + repository**. Los embedders, la pipeline y el CLI vienen en changes siguientes (`add-embedders`, `add-embedding-pipeline`).

## What Changes

- **BREAKING (schema)** Tabla `noticias`:
  - **Removidas:** `chroma_id VARCHAR(100)`, `embeddings_ok BOOLEAN`.
  - **Agregadas:** `embedding vector(N)` (nullable), `embedding_model VARCHAR(100)` (nullable), `embedding_at TIMESTAMPTZ` (nullable).
- Nueva migración Alembic `0002_pgvector.py`:
  - `CREATE EXTENSION IF NOT EXISTS vector`.
  - DROP de `chroma_id`, `embeddings_ok`.
  - ADD de las 3 columnas nuevas.
  - **NO crea el índice HNSW todavía** — se crea en una migración separada después de poblar los vectores (HNSW se construye más rápido sobre datos existentes; ver spec maestro `vectorization.md`).
- Nueva dependencia: `pgvector` (Python package) en `pyproject.toml`.
- Settings nuevos en `femiscraper/config.py`:
  - `EMBEDDING_MODEL: str` (default `"intfloat/multilingual-e5-base"` — placeholder, se actualiza post-eval).
  - `EMBEDDING_DIM: int` (default `768` — placeholder, se actualiza post-eval junto con la migración).
- `NoticiaRepository` gana tres métodos:
  - `pendientes_de_embedding(include_unclassified: bool = False) -> Iterator[Noticia]`.
  - `guardar_embedding(id: int, vector: list[float], model: str) -> None`.
  - `buscar_por_similitud(query_vec: list[float], top_k: int = 5, filtros: dict | None = None) -> list[tuple[Noticia, float]]`.
- Tests del repository en `tests/storage/test_repository.py` para los 3 métodos nuevos.

## Capabilities

### New Capabilities

(ninguna)

### Modified Capabilities

- `storage`: schema de `noticias` cambia (drop 2, add 3), Alembic gana `0002_pgvector.py`, `NoticiaRepository` expone API de F4.

## Impact

- **Código modificado:**
  - `femiscraper/storage/models.py` — drop `chroma_id`/`embeddings_ok`, add embedding columns con `pgvector.sqlalchemy.Vector`.
  - `femiscraper/storage/repository.py` — agrega 3 métodos F4.
  - `femiscraper/config.py` — agrega `EMBEDDING_MODEL`, `EMBEDDING_DIM`.
  - `tests/storage/test_repository.py` — tests de los 3 métodos.
  - `tests/conftest.py` — el fixture de DB debe correr `CREATE EXTENSION vector` antes de aplicar migraciones (si no está ya en el contenedor base).
- **Archivos nuevos:**
  - `alembic/versions/0002_pgvector.py`.
- **Dependencias:**
  - Agregar `pgvector` a `pyproject.toml` (cliente Python).
  - Postgres debe tener disponible la extensión `vector` — verificar en `docker-compose.yml`. Si la imagen actual `postgres:16-alpine` no la incluye, cambiar a `pgvector/pgvector:pg16` o equivalente.
- **Sin cambios** en CLI ni en scrapers.
- **Datos existentes:** la migración borra columnas `chroma_id` (todas NULL hoy, nada se pierde) y `embeddings_ok` (todas en `false` hoy, idem). Las 1558 noticias actuales arrancan con `embedding IS NULL` — quedan listas para indexar en el siguiente change.
