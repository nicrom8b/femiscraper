## Why

Con `add-pgvector-schema` (schema + repo) y `add-embedders` (productores de vectores) en su lugar, falta lo que pega ambos lados: una pipeline que itere las noticias pendientes, las embeba en batches, persista con auditoría y se ejecute desde el CLI. Sin esto, F4 queda con todas las partes pero sin runtime.

Además, ahora que vamos a tener vectores reales, podemos crear el índice HNSW para que `buscar_por_similitud` pase de scan secuencial a < 5 ms por query (necesario para F5/F6 que harán múltiples búsquedas por sesión).

## What Changes

- Nuevo módulo `femiscraper/embeddings/pipeline.py`:
  - Dataclass `PipelineStats(procesadas, fallidas, skipped, duracion_seg, modelo)`.
  - Clase `EmbeddingPipeline(embedder, repo, batch_size=32)`.
  - Método `run(include_unclassified: bool = False) -> PipelineStats` que itera `repo.pendientes_de_embedding(...)`, batchea, llama `embedder.embed_documents(batch)`, persiste con `repo.guardar_embedding(...)`, y registra stats.
  - Manejo de errores: fallas individuales (vector inválido, modelo rechaza un texto) → log + `stats.fallidas += 1` + continúa. Fallas catastróficas (rate limit persistente después de retries del embedder) → propaga.
- Nuevo subcomando `embed` en el CLI (`femiscraper/main.py`):
  - Args: `--model` (override), `--batch-size` (default 32), `--include-unclassified`, `--dry-run`.
  - `--dry-run`: cuenta pendientes y termina sin generar embeddings.
  - Selección de embedder según `--model` o `settings.EMBEDDING_MODEL`. Si el modelo configurado no es uno de los conocidos → error claro listando los soportados.
- Validación de dim coherente entre `embedder.dim` y `settings.EMBEDDING_DIM` antes de arrancar la pipeline (REQ-VEC-08). Si difieren → error con mensaje sobre cómo regenerar la migración.
- Nueva migración Alembic `0003_hnsw_index.py`:
  - `CREATE INDEX idx_noticias_embedding_hnsw ON noticias USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64)`.
  - Se aplica manualmente DESPUÉS del primer batch de embeddings (HNSW se construye más rápido sobre datos existentes).
  - `downgrade()` drop del índice.
- Tests:
  - `tests/embeddings/test_pipeline.py` usando `FakeEmbedder` + fixture `db_session` con pgvector:
    - Procesa solo pendientes (filtro por clasificación).
    - `include_unclassified=True` agrega sin_clasificar.
    - Idempotencia: re-run sin nuevos datos → `procesadas == 0`.
    - Falla parcial no aborta el batch.
    - Persiste `embedding_model` y `embedding_at` correctamente.
  - `tests/test_cli.py` (o equivalente) — tests del subcomando `embed --dry-run` y `embed` end-to-end con `FakeEmbedder`.

## Capabilities

### New Capabilities

- `embedding-pipeline`: contrato del módulo `femiscraper/embeddings/pipeline.py` — `EmbeddingPipeline`, `PipelineStats`, manejo de errores e idempotencia.

### Modified Capabilities

- `cli`: nuevo subcomando `embed` con sus argumentos y validaciones.
- `storage`: nueva migración `0003_hnsw_index.py` que agrega el índice HNSW.

## Impact

- **Código nuevo:**
  - `femiscraper/embeddings/pipeline.py`
  - `alembic/versions/0003_hnsw_index.py`
  - `tests/embeddings/test_pipeline.py`
  - Tests CLI para el subcomando `embed`.
- **Código modificado:**
  - `femiscraper/main.py` — nuevo subparser `embed` y handler `cmd_embed`.
- **Sin cambios de schema** más allá de la nueva migración (que solo agrega el índice, no tocan columnas).
- **Dependencias previas:**
  - `add-pgvector-schema` aplicado (columnas pgvector + métodos del repo).
  - `add-embedders` aplicado (al menos un `Embedder` concreto disponible).
- **Dependencias nuevas:** ninguna (todo lo que necesita ya está en pyproject por los changes anteriores).
