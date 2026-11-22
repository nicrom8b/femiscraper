## 1. Verificación previa (producción, solo lectura)

- [x] 1.1 Verificar en producción (2026-11-22): `alembic_version = 0010`, `FRAGMENTOS_ACTIVOS=true`, 2.518 relevantes indexadas y todas con fragmentos, 0 relevantes sin indexar, 2.492 con vector viejo, ingesta diaria indexando del 15 al 20/11 sin errores
- [x] 1.2 Confirmar que ningún consumidor externo lee `noticias.embedding` (el chatbot solo usa el MCP)

## 2. Tests primero

- [x] 2.1 Pasar a `guardar_fragmentos` los tests que preparan datos con `guardar_embedding` (`tests/storage/test_repository.py`, `test_repository_tipo_caso_mcp.py`, `test_repository_fragmentos.py`, `tests/embeddings/test_pipeline.py`, `tests/rag/test_integration.py`)
- [x] 2.2 Quitar los tests de `guardar_embedding`, de la rama `FRAGMENTOS_ACTIVOS=False` y las aserciones sobre `noticia.embedding`
- [x] 2.3 Test: una nota con `embedding_at` cargado y sin fragmentos no aparece en `buscar_por_similitud`
- [x] 2.4 Test: `Settings()` con `FRAGMENTOS_ACTIVOS=true` en el entorno se construye sin error
- [x] 2.5 Test de schema: `noticias` sin columna `embedding` ni índice HNSW, sin `Noticia.embedding` ni `guardar_embedding` (el downgrade se verifica a mano en 3.5)

## 3. Implementación

- [x] 3.1 Migración `alembic/versions/0011_drop_embedding_nota.py` (upgrade/downgrade según `design.md`)
- [x] 3.2 `models.py`: quitar `Noticia.embedding` y el índice `idx_noticias_embedding_hnsw`; `alembic check` en sync
- [x] 3.3 `repository.py`: quitar `guardar_embedding`, la rama vieja de `buscar_por_similitud` y la asignación en `quitar_del_indice`
- [x] 3.4 `config.py`: quitar `FRAGMENTOS_ACTIVOS`; `scripts/evaluar_retrieval.py` deja de leerlo
- [x] 3.5 Suite completa verde (`-m "not slow"`), `ruff check`, `alembic check`, upgrade/downgrade/upgrade en la base local

## 4. Documentación

- [x] 4.1 Specs: delta de `embedding-pipeline` (el requisito de fallas nombraba `guardar_embedding`). `ARCHITECTURE.md`, `README.md`, `.env.example`, `docs/eval_retrieval.md` y `openspec/specs/storage.md` sin el flag ni la columna; la vuelta atrás pasa a ser backup + código anterior

## 5. Despliegue (requiere OK explícito de Jorge)

- [ ] 5.1 Backup en el servidor: `pg_dump -t noticias` antes de tocar nada
- [ ] 5.2 Desplegar el código y `docker compose build ingest-job femiscraper-mcp`, fuera de los horarios de cron (06:00 y 13:00)
- [ ] 5.3 Recrear el MCP con `--no-deps` y reiniciar `chatbot-api-1`, con la base todavía en `0010`; prueba de humo (`search` y consulta al chatbot)
- [ ] 5.4 Aplicar la migración `0011` y repetir la prueba de humo
- [ ] 5.5 Quitar `FRAGMENTOS_ACTIVOS` del `.env` del servidor y observar la próxima corrida del scheduler (`TOTAL: ok`)
