## 1. Skeleton de paquetes y dependencias

- [x] 1.1 Crear `femiscraper/rag/__init__.py`, `femiscraper/rag/eval/__init__.py`, `tests/rag/__init__.py`, `tests/rag/eval/__init__.py` (vacíos)
- [x] 1.2 Agregar `pyyaml` y `rank-bm25` a dependencias: `uv add pyyaml rank-bm25`
- [x] 1.3 Agregar `jupyter` como dependencia opcional: `uv add --optional eval jupyter`
- [x] 1.4 Agregar `notebooks/cache/` al `.gitignore`
- [x] 1.5 Verificar imports: `uv run python -c "import yaml, rank_bm25; print(yaml.__version__, rank_bm25.__name__)"`

## 2. RAGFilters

- [x] 2.1 Crear tests en `tests/rag/test_filters.py` (6 tests: fecha inválida, clasificacion inválida, clasificaciones válidas, to_repo_dict con valores, to_repo_dict vacío, frozen)
- [x] 2.2 Correr tests — deben fallar por `ModuleNotFoundError`
- [x] 2.3 Implementar `femiscraper/rag/filters.py` con `CLASIFICACIONES_VALIDAS` y `RAGFilters` dataclass frozen
- [x] 2.4 Correr tests — 6 passed
- [x] 2.5 `uv run ruff check femiscraper/rag/filters.py tests/rag/test_filters.py` — sin errores

## 3. Extender buscar_por_similitud para listas

- [x] 3.1 Agregar tests en `tests/storage/test_repository.py`: `test_buscar_por_similitud_filtro_clasificacion_lista` y `test_buscar_por_similitud_filtro_fuente_lista`
- [x] 3.2 Correr tests nuevos — deben fallar
- [x] 3.3 Modificar `femiscraper/storage/repository.py`: reemplazar `== val` por rama `isinstance` que usa `.in_()` para colecciones en `clasificacion` y `fuente`
- [x] 3.4 Correr suite completa de storage: `uv run pytest tests/storage/test_repository.py -v` — todos pasan

## 4. Retriever, RetrievedDoc, RetrievalResult

- [x] 4.1 Crear `tests/rag/test_retriever.py` con 7 tests (top_k inválido, query vacío, top_k ordenado y rank 1-based, propaga filtros, filtros None cuando RAGFilters vacío, lista vacía sin excepción, metadata completa)
- [x] 4.2 Agregar 3 tests de logging a `tests/rag/test_retriever.py` (INFO con metadata mínima; DEBUG con ids y distancias; ningún record contiene el vector de embedding ni el `contenido`) usando `caplog` con `logger="femiscraper.rag.retriever"`
- [x] 4.3 Correr tests — deben fallar por `ModuleNotFoundError`
- [x] 4.4 Implementar `femiscraper/rag/retriever.py` con `MAX_TOP_K=100`, `RetrievedDoc`, `RetrievalResult`, `Retriever`; logger `logging.getLogger(__name__)` con INFO por query y DEBUG opcional con ids+distancias
- [x] 4.5 Correr tests — 10 passed (12 implementados)
- [x] 4.6 `uv run ruff check femiscraper/rag/retriever.py tests/rag/test_retriever.py` — sin errores

## 5. Subcomando CLI search

- [x] 5.1 Crear `tests/test_cli_search.py` con 5 tests (output json válido, output text, propaga filtros, query vacío código no-cero, top-k inválido código no-cero)
- [x] 5.2 Correr tests — deben fallar
- [x] 5.3 Implementar `_build_retriever` y `cmd_search` en `femiscraper/main.py`; agregar subparser `search` con todos los flags
- [x] 5.4 Correr tests — 5 passed
- [x] 5.5 Smoke test manual: `uv run python -m femiscraper.main search --help`
- [x] 5.6 `uv run ruff check femiscraper/main.py tests/test_cli_search.py` — sin errores

## 6. Métrica mrr

- [x] 6.1 Crear `tests/rag/eval/test_metrics.py` con 5 tests de MRR
- [x] 6.2 Correr tests — fallan por `ModuleNotFoundError`
- [x] 6.3 Crear `femiscraper/rag/eval/metrics.py` con `mrr`
- [x] 6.4 Correr tests — 5 passed

## 7. Métrica precision_at_k

- [x] 7.1 Agregar 6 tests de `precision_at_k` a `tests/rag/eval/test_metrics.py`
- [x] 7.2 Correr tests — 11 passed
- [x] 7.3 Agregar `precision_at_k` a `femiscraper/rag/eval/metrics.py`
- [x] 7.4 Correr tests — 11 passed

## 8. Métrica recall_at_k

- [x] 8.1 Agregar 5 tests de `recall_at_k` a `tests/rag/eval/test_metrics.py`
- [x] 8.2 Correr tests — 16 passed
- [x] 8.3 Agregar `recall_at_k` a `femiscraper/rag/eval/metrics.py`
- [x] 8.4 Correr tests — 16 passed

## 9. Métrica ndcg_at_k

- [x] 9.1 Agregar 5 tests de `ndcg_at_k` a `tests/rag/eval/test_metrics.py`
- [x] 9.2 Correr tests — 21 passed
- [x] 9.3 Agregar `ndcg_at_k` a `femiscraper/rag/eval/metrics.py`
- [x] 9.4 Correr tests — 21 passed
- [x] 9.5 `uv run ruff check femiscraper/rag/eval/metrics.py tests/rag/eval/test_metrics.py` — sin errores

## 10. Baseline BM25

- [x] 10.1 Crear `tests/rag/eval/test_bm25.py` con 5 tests (construye sin error, query devuelve relevantes al tope, determinista, query vacío lanza error, sin matches no rompe)
- [x] 10.2 Correr tests — fallan
- [x] 10.3 Crear `femiscraper/rag/eval/bm25.py` con `BM25Index`
- [x] 10.4 Correr tests — 5 passed
- [x] 10.5 `uv run ruff check femiscraper/rag/eval/bm25.py tests/rag/eval/test_bm25.py` — sin errores

## 11. Loader del eval set YAML

- [x] 11.1 Crear `tests/rag/eval/test_eval_set.py` con 4 tests (carga básica, archivo inexistente, ids duplicados, campos faltantes)
- [x] 11.2 Correr tests — fallan
- [x] 11.3 Crear `femiscraper/rag/eval/eval_set.py` con `QueryAnnotation` y `load_eval_set`
- [x] 11.4 Correr tests — 4 passed

## 12. Test de integración (slow) del Retriever

- [x] 12.1 Crear `tests/rag/test_integration.py` marcado `@pytest.mark.slow` y `@pytest.mark.integration` — 3 tests con DB real y modelo local `/tmp/multilingual-e5-base`
- [x] 12.2 Verificar que postgres está arriba: `docker compose ps`
- [x] 12.3 Correr tests slow: `uv run pytest tests/rag/test_integration.py -v -m slow` — 3 passed
- [x] 12.4 Confirmar que la suite normal NO los corre: `uv run pytest tests/rag/ -v -m "not slow"` — 48 passed, 3 deselected

## 13. Smoke test manual del CLI con DB real

- [x] 13.1 `uv run python -m femiscraper.main search "femicidio en La Quiaca" --top-k 5 --output text` — imprime 5 resultados
- [x] 13.2 `uv run python -m femiscraper.main search "violencia de genero" --fuente todojujuy --top-k 3 --output json | head -50` — JSON válido con fuente=todojujuy
- [x] 13.3 `uv run python -m femiscraper.main search "" && echo BUG || echo OK` — imprime OK

## 14. Borrador del eval set (20 queries)

- [x] 14.1 Crear directorio `data/` si no existe
- [x] 14.2 Crear `data/rag_eval_set.yaml` con las 20 queries propuestas (7 tipos: geografica, temporal, vinculo, modalidad, interseccional, estado_judicial, open_ended) con `relevant_ids: []`
- [x] 14.3 Validar: `uv run python -c "from pathlib import Path; from femiscraper.rag.eval.eval_set import load_eval_set; print(len(load_eval_set(Path('data/rag_eval_set.yaml'))), 'queries')"` — imprime "20 queries"

## 15. Scaffold del notebook de evaluación

- [x] 15.1 Crear directorio `notebooks/` si no existe
- [x] 15.2 Crear `notebooks/evaluacion_retrieval.ipynb` con las 8 secciones estructurales (setup, corpus, factories de embedders, cache de embeddings, retrieval matrix, BM25, tabla de métricas, análisis por tipo) — celdas de compute comentadas hasta tener anotaciones
- [x] 15.3 Verificar que el notebook abre sin error: ejecutado OK

## 16. Verificación final de la suite

- [x] 16.1 `uv run pytest -v -m "not slow"` — 200 passed
- [x] 16.2 `uv run ruff check femiscraper/rag/ tests/rag/ femiscraper/main.py tests/test_cli_search.py` — sin errores
- [x] 16.3 `uv run alembic check` — falla por HNSW index pre-existente (no introducido por este change)
- [x] 16.4 Smoke test integrado: `search "femicidio en La Quiaca" --top-k 5` + JSON con filtro + query vacío — 3/3 OK

## 17. Milestone — Sesión con la co-directora (manual, bloquea 18–20)

- [x] 17.1 Generar candidatos BM25 por query y exportar a `docs/eval_candidatos_bm25.md`
- [x] 17.2 Compartir `data/rag_eval_set.yaml` + `docs/eval_candidatos_bm25.md` con la co-directora
- [x] 17.3 Sesión de anotación: rellenar `relevant_ids` para las 20 queries — sesión B1 con la Dra. Gómez, 2026-10-12 (26 queries)
- [x] 17.4 Actualizar `data/rag_eval_set.yaml` con los relevant_ids anotados
- [x] 17.5 Validar que todas las queries tienen relevant_ids no vacíos — 23 con relevant_ids; q09, q14 y q15 vacías **por decisión explícita** (sin casos en el corpus). Completado además con pooling (36 juicios agregados)

## 18. Milestone — Correr eval completo (post-anotación)

- [x] 18.1 ~~Abrir notebook~~ Reemplazado por `scripts/evaluar_retrieval.py` (2026-10-12): el notebook comparaba las queries de cada modelo contra los vectores de e5 guardados en la base y tenía 3 de los 5 modelos. Ver `docs/eval_retrieval.md`: `uv run --extra eval jupyter lab notebooks/evaluacion_retrieval.ipynb`
- [x] 18.2 ~~Descomentar~~ n/a (ver 18.1) las celdas de cómputo (`RESULTS`, `BM25_RESULTS`, `DF_EMBEDDERS`, `DF_F5`, `por_tipo_df`)
- [x] 18.3 Ejecutado `scripts/evaluar_retrieval.py` en la imagen serve, corpus congelado (`fecha_scraping < 2026-07-11`)
- [x] 18.4 Ganador: `multilingual-e5-base` (MRR 0,558; nDCG@5 0,474; significativo contra BETO y mpnet)

## 19. Milestone — Escribir docs/eval_embedders.md (cierra F4)

- [x] 19.1 Tabla generada por el script (`--md`)
- [x] 19.2 Crear `docs/eval_embedders.md` con tabla comparativa + modelo seleccionado + justificación

## 20. Milestone — Escribir docs/eval_retrieval.md (entregable F5)

- [x] 20.1 Tablas generadas por el script, más búsqueda híbrida (RRF) y bootstrap pareado
- [x] 20.2 Crear `docs/eval_retrieval.md` con tabla sistema-vs-BM25 + análisis cualitativo por tipo + conclusiones

## 21. Milestone — Cierre en vault Obsidian (manual)

- [x] 21.1 Actualizar frontmatter de F4 en el vault: `estado: completada`, chunks D–G marcados `[x]`
- [x] 21.2 Actualizar frontmatter de F5 en el vault: `estado: completada`, alcance retrieval-only documentado

## 22. Milestone — Re-embeber si gana otro modelo (condicional)

- [x] 22.1 No aplica: ganó `intfloat/multilingual-e5-base`. (Solo si ganador ≠ `intfloat/multilingual-e5-base`) Actualizar `EMBEDDING_MODEL` y `EMBEDDING_DIM` en settings
- [x] 22.2 No aplica: ganó e5-base (22.1), sin cambio de modelo ni de dimensión; el índice luego se rehízo en `indexar-notas-fragmentadas`. (Solo si dim cambia) Generar y aplicar migración Alembic para alterar columna `embedding`
- [x] 22.3 No aplica: ganó e5-base (22.1), sin cambio de modelo ni de dimensión; el índice luego se rehízo en `indexar-notas-fragmentadas`. Re-embeber corpus: `uv run python -m femiscraper.main embed --model <ganador> --include-unclassified`
- [x] 22.4 No aplica: ganó e5-base (22.1), sin cambio de modelo ni de dimensión; el índice luego se rehízo en `indexar-notas-fragmentadas`. Smoke test post re-embeber: `uv run python -m femiscraper.main search "femicidio" --top-k 5 --output text`
