## Context

Este change cierra la Fase F4. `add-pgvector-schema` dio el schema y los métodos del repository; `add-embedders` dio los productores de vectores; este change orquesta ambos y los expone vía CLI.

El spec maestro `vectorization.md` documenta `EmbeddingPipeline` con responsabilidad acotada: iterar pendientes, batchear, llamar al embedder, persistir, contar. Sin lógica de retries (eso vive en los embedders) ni de cache (eso es del notebook). La pipeline es una pieza pequeña pero crítica — es lo que decide cuántas APIs se queman y cuán rápido se cae el sistema si algo falla.

## Goals / Non-Goals

**Goals:**
- Pipeline idempotente: re-correrla sin nuevos datos es seguro y barato.
- Robustez: fallas individuales no abortan el run; el operador ve qué falló al final.
- CLI usable: `embed --dry-run` para validar el universo antes de gastar; `embed` ejecuta; `--include-unclassified` permite debug.
- Índice HNSW como migración separada, aplicable después del primer batch (mejor rendimiento de construcción).

**Non-Goals:**
- Paralelizar el embedding (sentence-transformers ya usa batch interno; APIs serializan por design del SDK).
- Re-indexar al cambiar de modelo en caliente (cambio de modelo implica generar otra migración y limpiar la columna).
- Persistir el último batch fallido para retry diferido (no aplica al volumen del prototipo).

## Decisions

### Idempotencia natural (sin tabla de progreso)

**Decisión:** La pipeline es idempotente por construcción: `repo.pendientes_de_embedding()` filtra `WHERE embedding IS NULL`. Re-correr el comando solo procesa lo que falta.

**Alternativa considerada:** Tabla `pipeline_runs` con offset / cursor.

**Rationale:** El filtro en el repo es la única fuente de verdad. Una tabla de progreso introduce el problema clásico de sincronización (qué pasa si el proceso muere entre `UPDATE embedding` y `UPDATE pipeline_runs`). Para el volumen del prototipo (~500 docs relevantes) el overhead de re-listar pendientes es despreciable.

### Manejo de errores parciales

**Decisión:** Dos categorías:
- **Fallas recuperables del embedder** (`RateLimitError` con retries agotados, `TimeoutError`, etc.) → propaga al pipeline, que las cuenta como falla de **batch** completo: `stats.fallidas += len(batch_actual)` y aborta el run con el stats acumulado.
- **Fallas a nivel de texto individual** (vector vacío del embedder porque el texto era inválido, `ValueError` al persistir por dim mismatch puntual) → log + `stats.fallidas += 1` para esa noticia, continúa con el siguiente texto del batch.

**Rationale:** Spec maestro REQ-VEC-06 cubre el segundo caso. El primero no está explícito pero se deduce de "una falla parcial NO aborta el resto del batch ni del run" — los retries ya viven en el embedder; si un retry final falla, no tiene sentido seguir embebiendo con el mismo cliente.

### Validación de dim al inicio del run

**Decisión:** Antes de procesar el primer batch, comparar `embedder.dim == settings.EMBEDDING_DIM`. Si difieren → fallar con mensaje claro:
```
ERROR: el embedder voyage-3 produce vectores de dim=1024, pero la BD espera dim=768.
Generá una nueva migración Alembic para alterar la columna embedding.
```

**Alternativa considerada:** Fallar perezosamente en el primer `guardar_embedding` (REQ-VEC-08 ya cubre eso a nivel repo).

**Rationale:** Fallar antes del primer batch evita gastar cualquier llamada a la API. El check es trivial (un `if`). El error del repo sigue siendo el catch-all final.

### Selección del embedder por nombre conocido

**Decisión:** El handler `cmd_embed` mantiene un dict literal:
```python
_EMBEDDER_FACTORIES = {
    "intfloat/multilingual-e5-base": lambda: LocalEmbedder("intfloat/multilingual-e5-base", dim=768, passage_prefix="passage: ", query_prefix="query: "),
    "sentence-transformers/paraphrase-multilingual-mpnet-base-v2": lambda: LocalEmbedder("sentence-transformers/paraphrase-multilingual-mpnet-base-v2", dim=768),
    "hiiamsid/sentence_similarity_spanish_es": lambda: LocalEmbedder("hiiamsid/sentence_similarity_spanish_es", dim=768),
    "voyage-3": lambda: VoyageEmbedder("voyage-3"),
    "text-embedding-3-small": lambda: OpenAIEmbedder("text-embedding-3-small", dim=1536),
}
```

**Alternativa considerada:** Reflexión / entry points configurables vía `pyproject.toml`.

**Rationale:** Los 5 modelos están explícitamente listados en el spec maestro. Cualquier modelo nuevo requiere modificar el CLI y el dict — perfecto para que el cambio quede auditado en git. Reflexión / plugins son sobrediseño para 5 entradas.

### `--dry-run` cuenta pendientes y termina

**Decisión:** `embed --dry-run` ejecuta `repo.pendientes_de_embedding(include_unclassified=...)`, imprime el conteo total, y termina con código 0 sin invocar al embedder.

**Rationale:** Antes de gastar tiempo / dinero, el operador quiere saber cuántas noticias serán procesadas. Útil para estimar costo de APIs.

### Índice HNSW como migración separada

**Decisión:** `0003_hnsw_index.py` se aplica manualmente DESPUÉS de poblar el primer batch significativo (e.g., después del primer `embed` real). El operador ejecuta `alembic upgrade head` cuando esté listo.

**Alternativa considerada:** Crear el índice en el primer `embed` automáticamente.

**Rationale:** Spec maestro lo recomienda explícitamente. Crear el índice sobre 0 filas, después agregar 500, es subóptimo (pgvector construye mejor con datos presentes). Tener una migración explícita deja el control en manos del operador y mantiene el flujo Alembic estándar.

### Batch size 32 por default

**Decisión:** `EmbeddingPipeline(batch_size=32)` por default; configurable vía `--batch-size` del CLI.

**Rationale:** Es el default del spec maestro. Para los modelos locales en MPS/CPU es un buen balance entre throughput y memoria. Para APIs reduce el número de roundtrips. El usuario puede subirlo a 128 si la GPU es grande o bajarlo a 8 si hay restricciones.

## Risks / Trade-offs

- **Cambio de modelo en producción** → requiere DROP del índice HNSW + ALTER COLUMN + recreación del índice + re-embed completo. **Mitigación:** documentar en CHANGELOG / migration plan del change que reemplace `EMBEDDING_DIM`.
- **Rate limit catastrófico de Voyage/OpenAI** → la pipeline corta el run; el operador ve `stats.procesadas` parcial y puede re-correr para los pendientes. Bajo riesgo dado el volumen (~500 docs).
- **Tests con `FakeEmbedder` no detectan bugs específicos del SDK real** → los tests del embedder concreto (en `add-embedders`) los cubren con mocks específicos del SDK. Esto change valida la pipeline, no los embedders.
- **Migración HNSW con índice vacío vs poblado** → si el operador olvida correr `embed` antes de aplicar `0003`, el índice se construye sobre 0 vectores. No es un error, solo desperdicia el beneficio. **Mitigación:** documentar en el comentario del archivo de migración.

## Migration Plan

1. Asegurar que `add-pgvector-schema` y `add-embedders` están aplicados y en verde.
2. Implementar este change.
3. Aplicar la migración 0003 manualmente DESPUÉS del primer `embed` real:
   ```bash
   uv run python -m femiscraper embed             # poblar embeddings primera vez
   uv run alembic upgrade head                    # aplicar 0003_hnsw_index
   ```

**Rollback:**
- `uv run alembic downgrade -1` drop del índice HNSW. Los embeddings quedan intactos.
- Si hay que revertir el módulo `pipeline.py`, los embeddings ya generados se quedan en la BD; no hay que limpiar.
