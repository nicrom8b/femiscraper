# Tasks — add-ingest-command

## 1. Extracción de classify_pending

- [x] 1.1 Tests en `tests/test_cli_train.py` (o nuevo `tests/classifier/test_batch.py`): `classify_pending(session, model_path, batch_size)` clasifica los `sin_clasificar`, devuelve dict de counts por clase, commitea
- [x] 1.2 Correr tests — deben fallar
- [x] 1.3 Extraer la lógica de `cmd_classify` (loop + `_flush_classify_batch` + commit) a `classify_pending` en `femiscraper/classifier/batch.py`; `cmd_classify` pasa a delegar
- [x] 1.4 Correr tests nuevos + suite existente de classify — verdes, sin regresión
- [x] 1.5 `uv run ruff check` — sin errores

## 2. IngestStats + StageResult

- [x] 2.1 Crear `tests/test_ingest.py` con tests de los dataclasses: `StageResult`, `IngestStats.ok` derivado de stages, `skipped`
- [x] 2.2 Correr — fallan por módulo inexistente
- [x] 2.3 Implementar dataclasses en `femiscraper/ingest.py`
- [x] 2.4 Correr — verdes

## 3. IngestPipeline — secuencia y aborto

- [x] 3.1 Tests con stages fake: (a) los 3 OK → `stats.ok=True`, 3 StageResults; (b) stage 1 falla siempre → stages 2-3 NO invocados, `stats.ok=False`, stage fallido identificado
- [x] 3.2 Correr — fallan
- [x] 3.3 Implementar `IngestPipeline.run()` con ejecución secuencial y corte en fallo
- [x] 3.4 Correr — verdes

## 4. Retry con backoff

- [x] 4.1 Tests: (a) stage falla 1 vez y el 2° intento OK → `intentos=2`, pipeline sigue; (b) `retries=2` y stage falla 3 veces → aborta; (c) sleep fake recibe `[30.0]` para 1 reintento y `[30.0, 60.0]` para 2 (backoff exponencial); (d) `KeyboardInterrupt` no se reintenta
- [x] 4.2 Correr — fallan
- [x] 4.3 Implementar retry loop con `backoff_base * 2^(n-1)` y `sleep` inyectable
- [x] 4.4 Correr — verdes

## 5. Advisory lock

- [x] 5.1 Test unit: lock provider fake devuelve `False` → `stats.skipped=True`, ningún stage invocado, sin excepción
- [x] 5.2 Test integration (marker `integration`): sesión A toma `pg_try_advisory_lock(INGEST_LOCK_KEY)` → sesión B recibe `False`; A cierra conexión → B recibe `True`
- [x] 5.3 Correr — fallan
- [x] 5.4 Implementar toma/liberación del lock en `IngestPipeline.run()` con conexión dedicada (context manager)
- [x] 5.5 Correr — verdes (integration requiere `docker compose up -d postgres`)

## 6. Resumen estructurado

- [x] 6.1 Test: `format_resumen(stats)` produce las líneas por stage + línea `TOTAL:` con ok/FALLO (ver design.md §5)
- [x] 6.2 Correr — falla
- [x] 6.3 Implementar `format_resumen`
- [x] 6.4 Correr — verde

## 7. Subcomando CLI

- [x] 7.1 Tests en `tests/test_cli_ingest.py`: (a) `ingest --help` lista `--retries`, `--backoff-base`, `--model`, `--batch-size`, `--classifier-model`; (b) con pipeline mockeado OK → exit 0; (c) pipeline con fallo → exit 1; (d) skipped → exit 0
- [x] 7.2 Correr — fallan
- [x] 7.3 Implementar `cmd_ingest` en `main.py`: wiring de los 3 stages reales (ScraperRunner / classify_pending / EmbeddingPipeline), parser, exit codes
- [x] 7.4 Correr — verdes
- [x] 7.5 `uv run ruff check` + suite completa `-m "not slow"` — sin regresión

## 8. Verificación end-to-end

- [x] 8.1 `docker compose up -d postgres` + `uv run python -m femiscraper.main ingest --retries 0` — corre el pipeline real completo, verificado con persistencia real confirmada: `scrape: ok (39.0s) → classify: ok (1.0s) → embed: ok, 0 embebidas/0 fallidas (3.3s) → TOTAL: ok (43.4s)`, exit 0. Requirió dos fixes descubiertos durante la verificación: (a) soporte de ruta local (`--model /tmp/multilingual-e5-base`) en `_resolve_embedder` (compartido entre `cmd_embed`/`_build_retriever`/`_ingest_stage_embed`) porque el modelo HF por defecto no resuelve por el proxy de red (limitación de entorno); (b) **bug preexistente crítico**: `cmd_embed`/`_ingest_stage_embed` nunca llamaban `session.commit()` — el pipeline reportaba éxito pero no persistía ningún embedding (confirmado empíricamente rastreando una fila específica). Corregido agregando `session.commit()` en ambos + test de regresión (`test_embed_commitea_la_sesion_tras_correr_el_pipeline`, `test_ingest_stage_embed_commitea_la_sesion`)
- [x] 8.2 Segunda invocación inmediata en paralelo (dos terminales) — la segunda hace skip por lock con exit 0
- [x] 8.3 Actualizar `ARCHITECTURE.md` y `README.md` con el subcomando
