## Context

El proyecto tiene Postgres 16 + Alembic ya operando con la migración `0001_initial.py`. El modelo `Noticia` (`femiscraper/storage/models.py:99-100`) declara dos columnas placeholder del plan original con ChromaDB (`chroma_id`, `embeddings_ok`) que el spec maestro `vectorization.md` deja explícitamente sin uso.

El cambio formaliza la decisión de usar **pgvector** (extensión Postgres) en lugar de ChromaDB. Es el primer slice de la Fase F4. Sin este change, no se puede arrancar con embedders ni pipeline.

Imagen actual del contenedor Postgres: `postgres:16-alpine` (`docker-compose.yml:4`). Esa imagen no incluye la extensión `vector`; hay que cambiarla por una que sí — o instalarla en runtime, lo cual es más frágil.

## Goals / Non-Goals

**Goals:**
- Migración Alembic reversible que deje el schema listo para que el siguiente change inserte vectores.
- Repository expone los 3 métodos F4 con contratos verificables vía tests.
- Settings parametrizan el modelo y la dim del embedding desde `.env` (post-eval se actualizan).

**Non-Goals:**
- Generar embeddings (lo hace `add-embedders` + `add-embedding-pipeline`).
- Crear el índice HNSW (se difiere hasta tener vectores reales — el spec maestro lo recomienda explícitamente).
- Elegir el modelo definitivo (eval futuro decide; el default es placeholder).

## Decisions

### Imagen Postgres con pgvector

**Decisión:** Cambiar `docker-compose.yml` de `postgres:16-alpine` a `pgvector/pgvector:pg16` (imagen oficial de la comunidad pgvector, basada en Postgres 16 estándar — no Alpine).

**Alternativas consideradas:**
- Mantener `postgres:16-alpine` e instalar `pgvector` en runtime — frágil, requiere build custom.
- Imagen `ankane/pgvector` — deprecada en favor de `pgvector/pgvector`.

**Rationale:** `pgvector/pgvector:pg16` es la opción oficial recomendada por el proyecto pgvector, distribuida via Docker Hub. Reproducible y cero código custom. Trade-off: imagen ~50MB más grande que Alpine (irrelevante para dev/TF).

### Dim del vector parametrizada vs hardcoded

**Decisión:** En la migración `0002_pgvector.py`, leer `settings.EMBEDDING_DIM` para fijar la dimensión del `Vector(N)`. El default de settings es `768`, justificado por el modelo placeholder `intfloat/multilingual-e5-base`.

**Alternativa considerada:** Hardcodear `768` directamente en la migración.

**Rationale:** El spec maestro explica que la dim queda fija en la migración según el ganador del eval (768 para e5/mpnet/hiiamsid, 1024 para voyage-3, 1536 para text-embedding-3-small). Si post-eval el ganador es voyage-3, se genera una migración nueva que altera el tipo (`ALTER COLUMN embedding TYPE vector(1024)`). Para evitar tener que regenerar `0002` manualmente, leemos el valor de settings al momento de generar el archivo, lo congelamos como literal en el archivo de migración (los `migrations` son inmutables una vez aplicados), y documentamos el valor en una constante `EMBEDDING_DIM = 768` en el header del archivo. Si el modelo cambia, el operador edita la constante o genera una migración nueva.

### Drop de `chroma_id` y `embeddings_ok` en la misma migración

**Decisión:** Los DROP COLUMN se hacen en `0002_pgvector.py`, no en una migración separada.

**Rationale:** Las dos columnas están en estado "muerto" — el código nunca las usa fuera del modelo y todos los registros actuales las tienen en NULL/false. Separarlos en dos migraciones no aporta nada y agrega un punto extra de rollback. El downgrade restaura ambas columnas.

### Sin índice HNSW en este change

**Decisión:** La migración `0002_pgvector.py` crea las columnas pero no el índice. El índice HNSW será una migración separada (`0003_hnsw_index.py`) que se genere y aplique después del primer batch de embeddings.

**Rationale:** El spec maestro de `vectorization.md` documenta: *"Solo se crea el índice después de poblar los vectores (HNSW se construye más rápido sobre datos existentes)"*. Crearlo vacío y luego poblar es válido pero subóptimo, y nos obliga a saber la dim antes de tiempo. Posponer el índice hasta `add-embedding-pipeline` es coherente con la dependencia natural del slice.

### `buscar_por_similitud` en este change

**Decisión:** Implementar `buscar_por_similitud` ahora, aunque su consumidor real (F5/F6) no exista todavía.

**Alternativa considerada:** Diferirlo a `add-embedding-pipeline` con los otros métodos del repo.

**Rationale:** Forma parte del contrato público del repository declarado en `storage.md`. Definirlo ahora permite tests E2E del flujo completo (insertar vector → consultar). Sin índice HNSW la query usa scan secuencial, lo cual está bien para tests y para los ~500 vectores que el corpus tendrá inicialmente.

### Pendientes_de_embedding con filtro por clasificación

**Decisión:** El default es `clasificacion IN ('femicidio', 'tentativa')`. La flag `include_unclassified=True` agrega también `'sin_clasificar'`.

**Rationale:** Es el contrato del spec maestro REQ-STR-05 / REQ-STR-05b. Evita gastar cómputo/dinero embebiendo artículos que F3 ya marcó como irrelevantes (que son la mayoría). El flag debug agrega `sin_clasificar` (no `irrelevante`) — los irrelevantes nunca se embeben.

## Risks / Trade-offs

- **Cambio de imagen Docker** → ya hay un volumen `postgres_data` con datos. Cambiar la imagen base de Alpine a Debian podría requerir un `pg_dump` + `pg_restore`. → **Mitigación:** verificar compatibilidad de protocolo (es Postgres 16 en ambos casos, debería funcionar con el mismo volume). Documentar en tasks un paso de "backup antes de cambiar la imagen".
- **`pgvector` Python package** agrega dependencia → bajo impacto (1 paquete maduro, MIT-licensed).
- **`Vector(N)` con N=768 placeholder** → si el ganador del eval tiene dim distinta, hay que generar otra migración. **Mitigación:** documentado en design y en tasks.
- **`buscar_por_similitud` sin índice HNSW** → en este punto del proyecto, scan secuencial sobre ~500 filas es < 5ms; no es problema. Cuando el corpus crezca (extensión histórica F2), se aplica `0003_hnsw_index.py`.
- **Tests requieren `CREATE EXTENSION vector`** → si el fixture `db_session` usa `pytest-postgresql`, ese contenedor también debe ser pgvector. **Mitigación:** documentado en tasks. Si el fixture levanta el Postgres "real" via docker-compose, basta con el cambio de imagen.

## Migration Plan

1. Actualizar `docker-compose.yml` → nueva imagen.
2. `docker compose down && docker compose up -d postgres` (preserva el volumen).
3. Verificar manualmente: `docker exec femiscraper-postgres-1 psql -U femiscraper -d femiscraper -c "CREATE EXTENSION IF NOT EXISTS vector;"`.
4. Generar y aplicar `0002_pgvector.py`.
5. Correr la suite de tests.

**Rollback:**
- `uv run alembic downgrade -1` recrea `chroma_id` y `embeddings_ok`, dropea `embedding`, `embedding_model`, `embedding_at`. La extensión `vector` se deja instalada (puede estar en uso por otras tablas).
- Para volver a la imagen Alpine: revertir `docker-compose.yml`. El volumen es compatible.
