## Context

Desde el 2026-11-14 la búsqueda de producción usa `noticia_fragmentos` (`FRAGMENTOS_ACTIVOS=true`). El vector único `noticias.embedding` ya no se escribe: lo único que lo toca es `quitar_del_indice` (lo pone en `NULL`), la rama `FRAGMENTOS_ACTIVOS=False` de `buscar_por_similitud` y `guardar_embedding`, que solo usan los tests.

Estado verificado en producción el 2026-11-22 (solo lectura):

- `alembic_version = 0010`, `FRAGMENTOS_ACTIVOS=true` en el `.env` del servidor.
- 2.518 notas relevantes indexadas, todas con fragmentos (6.102 fragmentos); 0 indexadas sin fragmentos; 0 relevantes sin indexar.
- 2.492 notas con vector viejo, todas relevantes; las 26 indexadas después del 2026-11-14 no lo tienen.
- Ingesta diaria indexando notas nuevas del 15 al 20 de noviembre sin errores; el 21 y 22 corrió y no entraron relevantes. El servidor se reinició el 2026-11-20 y los servicios volvieron solos.
- `idx_noticias_embedding_hnsw` ocupa 14 MB.
- Ningún consumidor externo lee la columna: el chatbot (`siempre-vivas`) accede solo por el MCP.

## Goals / Non-Goals

**Goals:**
- Un solo camino de búsqueda (fragmentos), sin flag.
- Quitar la columna, su índice y `guardar_embedding`.
- Tests que preparan datos con `guardar_fragmentos`.

**Non-Goals:**
- Tocar `embedding_model` / `embedding_at`: siguen marcando «nota indexada».
- Cambiar el índice de `noticia_fragmentos` o la fragmentación.

## Decisions

### 1. Migración `0011_drop_embedding_nota`

`upgrade`: `DROP INDEX IF EXISTS idx_noticias_embedding_hnsw` y `drop_column("noticias", "embedding")`.
`downgrade`: vuelve a crear la columna (`vector(768)`, nullable) y el índice HNSW con los mismos parámetros, **vacíos**. Los vectores viejos no se recuperan con el downgrade: para eso está el backup previo (`pg_dump` de la tabla antes de migrar).

Numeración: `0011`, porque `0009` y `0010` ya existen (la propuesta decía `0010`).

### 2. `buscar_por_similitud` queda solo con fragmentos

El cuerpo de `_buscar_por_fragmentos` pasa a ser el de `buscar_por_similitud`. Se elimina `FRAGMENTOS_ACTIVOS` de `config.py`. Pydantic settings ignora variables extra del `.env`, así que dejar `FRAGMENTOS_ACTIVOS=true` en el `.env` del servidor no rompe el arranque (verificar en el test de settings); se quita igual por prolijidad.

### 3. Orden de despliegue: código primero, migración después

Ningún contenedor aplica migraciones al arrancar (se aplican a mano). El código nuevo no menciona la columna, así que funciona igual contra una base en `0010` (con la columna) que en `0011`. Al revés no: un proceso con el código viejo incluye `noticias.embedding` en cada `SELECT` del ORM y falla si la columna ya no existe. Por eso:

1. Backup: `pg_dump -t noticias` en el servidor.
2. Desplegar el código y hacer `docker compose build ingest-job femiscraper-mcp`, fuera de los horarios de cron (06:00 y 13:00).
3. Recrear el MCP con `--no-deps` y reiniciar `chatbot-api-1`. La base sigue en `0010`.
4. Prueba de humo con la columna todavía presente: `search` y una consulta al chatbot.
5. Recién entonces, `alembic upgrade head` (aplica `0011`) y repetir la prueba de humo.
6. Quitar `FRAGMENTOS_ACTIVOS` del `.env` del servidor y observar la próxima corrida del scheduler.

Si algo falla entre los pasos 2 y 4, se vuelve al código anterior sin haber tocado datos.

## Risks / Trade-offs

- **Borrado irreversible de 2.492 vectores** → backup previo; la reversión real es `embed --reindexar` con el código anterior.
- **Un proceso con el código viejo cuando se borra la columna** → la migración va al final, con el MCP ya recreado y el `ingest-job` reconstruido; fuera de los horarios de cron no hay jobs en curso.
