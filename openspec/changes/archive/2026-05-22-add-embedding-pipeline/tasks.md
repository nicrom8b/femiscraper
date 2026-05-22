## 1. Dataclass PipelineStats y clase EmbeddingPipeline

- [x] 1.1 Crear `femiscraper/embeddings/pipeline.py` con:
  - `@dataclass PipelineStats(procesadas: int, fallidas: int, skipped: int, duracion_seg: float, modelo: str)` (todos con defaults sensatos para inicializar incrementalmente).
  - `class EmbeddingPipeline:` con `__init__(embedder, repo, batch_size=32)`.

## 2. Validación de dim al inicio de run()

- [x] 2.1 En `EmbeddingPipeline.run(...)`, comparar `self._embedder.dim == settings.EMBEDDING_DIM`. Si difieren → `raise ValueError(f"...")` con mensaje claro.

## 3. Loop principal de run()

- [x] 3.1 Inicializar `stats = PipelineStats(procesadas=0, fallidas=0, skipped=0, duracion_seg=0, modelo=embedder.name)` y `t0 = time.monotonic()`.
- [x] 3.2 Iterar `repo.pendientes_de_embedding(include_unclassified=include_unclassified)`, juntando en `batch: list[Noticia]` de hasta `batch_size`.
- [x] 3.3 Cuando el batch está lleno o se acabó el iterador:
  - `textos = [n.contenido for n in batch]`
  - try: `vectores = self._embedder.embed_documents(textos)`
  - except (RateLimitError, TimeoutError, etc.) recuperables-de-última-instancia: log + `stats.fallidas += len(batch)`, break (abortar run).
  - Para cada `(noticia, vector)`:
    - try: `repo.guardar_embedding(noticia.id, vector, embedder.name)` + `stats.procesadas += 1`.
    - except (`ValueError` por dim, etc.): log con `noticia.id`, `stats.fallidas += 1`, continuar.
  - Vaciar `batch` y seguir.
- [x] 3.4 Al terminar (sea por iterator agotado o por break): `stats.duracion_seg = time.monotonic() - t0` y retornar.

## 4. Tests del pipeline con FakeEmbedder

- [x] 4.1 Crear `tests/embeddings/test_pipeline.py` que use `FakeEmbedder` (definido en `tests/embeddings/conftest.py` por el change `add-embedders`) + `db_session`:
  - `test_pipeline_procesa_solo_pendientes`.
  - `test_pipeline_include_unclassified_agrega_sin_clasificar`.
  - `test_pipeline_idempotente` (segundo run → procesadas=0).
  - `test_pipeline_persiste_embedding_model_y_at`.
  - `test_pipeline_stats_modelo_refleja_embedder`.
  - `test_pipeline_batch_size_respetado` (spy sobre `embed_documents`).
  - `test_pipeline_dim_mismatch_falla_antes_de_invocar_embedder` (usar FakeEmbedder con dim distinto a `settings.EMBEDDING_DIM`).
  - `test_pipeline_falla_individual_no_aborta` (mock de `guardar_embedding` que falla para un id específico).
  - `test_pipeline_falla_embedder_aborta_con_stats_parcial` (FakeEmbedder que lanza al tercer batch).

## 5. CLI: subcomando embed

- [x] 5.1 En `femiscraper/main.py`, agregar:
  - Dict literal `_EMBEDDER_FACTORIES: dict[str, Callable[[], Embedder]]` con los 5 modelos del spec (constructores con prefijos/dim correctos).
  - Subparser `embed` con args `--model`, `--batch-size` (default 32), `--include-unclassified` (action store_true), `--dry-run` (action store_true).
  - Handler `cmd_embed`:
    - Resolver `modelo = args.model or settings.EMBEDDING_MODEL`.
    - Si `modelo not in _EMBEDDER_FACTORIES`: stderr + `sys.exit(1)`.
    - Si `--dry-run`: abrir `SessionLocal`, `repo.pendientes_de_embedding(include_unclassified=...)`, contar e imprimir, return.
    - Construir embedder via factory.
    - Construir `EmbeddingPipeline(embedder, repo, batch_size=args.batch_size)`.
    - Llamar `pipeline.run(include_unclassified=args.include_unclassified)`.
    - Imprimir resumen (procesadas / fallidas / skipped / duración / modelo).
    - Capturar `ValueError` de dim mismatch → stderr + `sys.exit(1)`.

## 6. Tests del CLI

- [x] 6.1 En `tests/test_cli_embed.py` (o el archivo de tests CLI existente):
  - `test_embed_dry_run_imprime_conteo_y_no_invoca_embedder` (mock al factory).
  - `test_embed_modelo_desconocido_sale_no_cero`.
  - `test_embed_modelo_override_via_flag`.
  - `test_embed_include_unclassified_propaga_a_pipeline`.
  - `test_embed_batch_size_propaga_a_pipeline`.
  - `test_embed_dim_mismatch_sale_no_cero_sin_invocar_embedder` (settings.EMBEDDING_DIM=768, modelo=voyage-3 con dim=1024).

## 7. Migración Alembic 0003_hnsw_index

- [x] 7.1 Generar la migración: `uv run alembic revision -m "hnsw_index_embedding"` (sin autogenerate).
- [x] 7.2 Implementar `upgrade()`:
  ```python
  op.execute("""
      CREATE INDEX idx_noticias_embedding_hnsw
      ON noticias
      USING hnsw (embedding vector_cosine_ops)
      WITH (m = 16, ef_construction = 64);
  """)
  ```
- [x] 7.3 Implementar `downgrade()`: `op.execute("DROP INDEX IF EXISTS idx_noticias_embedding_hnsw")`.
- [x] 7.4 Documentar en el header del archivo: "Aplicar DESPUÉS de poblar embeddings reales para mejor rendimiento de construcción del índice."

## 8. Verificación

- [x] 8.1 `uv run pytest tests/embeddings/ tests/test_cli_embed.py -v` — todos los tests pasan.
- [x] 8.2 `uv run python -m femiscraper.main embed --help` — muestra el subcomando con todos los flags.
- [x] 8.3 `uv run python -m femiscraper.main embed --dry-run` — imprime conteo y termina con código 0.
- [x] 8.4 `uv run python -m femiscraper.main embed --model modelo-falso` — termina con código no-cero.
- [x] 8.5 End-to-end con modelo local (puede ser slow):
  - `uv run python -m femiscraper.main embed --model intfloat/multilingual-e5-base` (asumiendo settings dim=768 y noticias clasificadas disponibles, o usar `--include-unclassified` si F3 todavía no corrió)
  - Verificar `SELECT count(*) FROM noticias WHERE embedding IS NOT NULL` > 0.
- [x] 8.6 `uv run alembic upgrade head` aplica `0003_hnsw_index`.
- [x] 8.7 Verificar el índice en psql: `\d noticias` muestra `idx_noticias_embedding_hnsw`.
- [x] 8.8 `uv run alembic downgrade -1` drop del índice; volver `upgrade head`.
- [x] 8.9 `uv run ruff check femiscraper/embeddings/pipeline.py femiscraper/main.py alembic/versions/0003_hnsw_index.py tests/embeddings/test_pipeline.py` — sin errores.
- [x] 8.10 `uv run openspec validate add-embedding-pipeline --strict` — sigue válido.
