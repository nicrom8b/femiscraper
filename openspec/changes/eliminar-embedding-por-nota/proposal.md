## Why

El cambio `indexar-notas-fragmentadas` (desplegado el 2026-11-14) pasó el índice semántico a la tabla `noticia_fragmentos`, pero conservó el vector único por nota (`noticias.embedding`), su índice HNSW y el flag `FRAGMENTOS_ACTIVOS` para poder volver atrás. Una vez validado el índice nuevo en operación, ese camino viejo es código muerto: ocupa espacio, mantiene dos ramas en `buscar_por_similitud` y deja de ser una vuelta atrás real, porque las notas ingresadas después del 2026-11-14 no tienen vector viejo.

## What Changes

- **BREAKING** Migración que elimina la columna `noticias.embedding` y el índice `idx_noticias_embedding_hnsw`. Sin vuelta atrás por flag; la reversión pasa a ser `embed --reindexar` con el código anterior.
- Se elimina el setting `FRAGMENTOS_ACTIVOS` y la rama de `buscar_por_similitud` que consulta `noticias.embedding`.
- Se elimina `NoticiaRepository.guardar_embedding`; los tests que lo usan para preparar datos pasan a `guardar_fragmentos`.
- `ARCHITECTURE.md`, `README.md` y `.env.example` dejan de mencionar el flag y la columna.

Condición para aplicar este cambio: al menos dos semanas de operación del índice por fragmentos sin incidentes y con la ingesta diaria indexando notas nuevas.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities
- `storage`: la búsqueda por similitud deja de tener un modo sobre `noticias.embedding`; se eliminan la columna, su índice y `guardar_embedding`.

## Impact

- **Código**: `femiscraper/storage/models.py`, `femiscraper/storage/repository.py`, `femiscraper/config.py`, migración `0010`, tests de `storage`, `rag` y `embeddings` que usan `guardar_embedding`.
- **Base de datos**: se liberan los 2.492 vectores viejos y su índice HNSW. Hacer backup antes.
- **Despliegue**: rebuild de las imágenes `serve`, quitar `FRAGMENTOS_ACTIVOS` del `.env` del servidor, recrear el MCP y reiniciar el chatbot.
