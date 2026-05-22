## 1. Infraestructura Postgres con pgvector

- [x] 1.1 Cambiar `docker-compose.yml`: `image: postgres:16-alpine` → `image: pgvector/pgvector:pg16`
- [x] 1.2 Documentar en `CLAUDE.md` la nueva imagen y el comando para verificar la extensión:
  ```
  docker exec femiscraper-postgres-1 psql -U femiscraper -d femiscraper -c "CREATE EXTENSION IF NOT EXISTS vector;"
  ```
- [x] 1.3 Backup de seguridad antes del cambio: `docker exec femiscraper-postgres-1 pg_dump -U femiscraper -d femiscraper | gzip > data/snapshots/pre-pgvector-$(date +%Y%m%d).sql.gz`
- [x] 1.4 `docker compose down && docker compose up -d postgres` y validar health check

## 2. Dependencia Python y settings

- [x] 2.1 Agregar `pgvector` al `pyproject.toml` (`uv add pgvector`)
- [x] 2.2 Agregar a `femiscraper/config.py`:
  - `EMBEDDING_MODEL: str = "intfloat/multilingual-e5-base"`
  - `EMBEDDING_DIM: int = 768`
- [x] 2.3 Agregar al `.env.example`:
  - `EMBEDDING_MODEL=intfloat/multilingual-e5-base`
  - `EMBEDDING_DIM=768`
- [x] 2.4 `uv run python -c "from pgvector.sqlalchemy import Vector; print(Vector)"` para validar instalación

## 3. Modelo SQLAlchemy

- [x] 3.1 En `femiscraper/storage/models.py`:
  - Importar `from pgvector.sqlalchemy import Vector`
  - Importar `from femiscraper.config import settings`
  - Eliminar las columnas `chroma_id` y `embeddings_ok`
  - Agregar `embedding = Column(Vector(settings.EMBEDDING_DIM), nullable=True)`
  - Agregar `embedding_model = Column(String(100), nullable=True)`
  - Agregar `embedding_at = Column(DateTime(timezone=True), nullable=True)`

## 4. Migración Alembic `0002_pgvector.py`

- [x] 4.1 Generar la migración: `uv run alembic revision -m "pgvector_schema"` (sin `--autogenerate` para tener control fino)
- [x] 4.2 Implementar `upgrade()`:
  - `op.execute("CREATE EXTENSION IF NOT EXISTS vector")`
  - `op.drop_column("noticias", "chroma_id")`
  - `op.drop_column("noticias", "embeddings_ok")`
  - `op.add_column("noticias", sa.Column("embedding", Vector(768), nullable=True))` — la dim queda como literal `768` en el archivo (constante `EMBEDDING_DIM = 768` en el header del archivo para documentación)
  - `op.add_column("noticias", sa.Column("embedding_model", sa.String(100), nullable=True))`
  - `op.add_column("noticias", sa.Column("embedding_at", sa.DateTime(timezone=True), nullable=True))`
- [x] 4.3 Implementar `downgrade()` simétrico:
  - Drop de las 3 columnas nuevas en orden inverso
  - Re-add `embeddings_ok` (Boolean, nullable=False, server_default="false")
  - Re-add `chroma_id` (String(100), nullable=True)
  - NO desinstalar la extensión `vector` (puede estar en uso por otras tablas)
- [x] 4.4 Aplicar: `uv run alembic upgrade head`
- [x] 4.5 Verificar: `uv run alembic check` retorna OK
- [x] 4.6 Verificar manualmente con psql: las 3 columnas existen, las 2 viejas no
- [x] 4.7 Probar rollback: `uv run alembic downgrade -1`, verificar schema previo, volver a `upgrade head`

## 5. Repository: pendientes_de_embedding

- [x] 5.1 Agregar `NoticiaRepository.pendientes_de_embedding(include_unclassified: bool = False) -> Iterator[Noticia]` en `femiscraper/storage/repository.py`:
  - Query base: `WHERE embedding IS NULL`
  - Si `include_unclassified=False`: AND `clasificacion IN ('femicidio', 'tentativa')`
  - Si `include_unclassified=True`: AND `clasificacion IN ('femicidio', 'tentativa', 'sin_clasificar')`
  - `ORDER BY fecha DESC`
  - Retorna iterator (no list)
- [x] 5.2 Tests en `tests/storage/test_repository.py`:
  - `test_pendientes_default_excluye_irrelevantes_y_sin_clasificar`
  - `test_pendientes_include_unclassified_agrega_sin_clasificar`
  - `test_pendientes_excluye_noticias_con_embedding`
  - `test_pendientes_orden_fecha_desc`

## 6. Repository: guardar_embedding

- [x] 6.1 Agregar `NoticiaRepository.guardar_embedding(id: int, vector: list[float], model: str) -> None`:
  - UPDATE de `embedding`, `embedding_model`, `embedding_at = func.now()` en una sola transacción
  - Validar `len(vector) == settings.EMBEDDING_DIM`; si no, levantar `ValueError` con mensaje claro
- [x] 6.2 Tests:
  - `test_guardar_embedding_persiste_vector_modelo_y_timestamp`
  - `test_guardar_embedding_sobrescribe_existente_actualiza_audit`
  - `test_guardar_embedding_dim_mismatch_levanta_error`

## 7. Repository: buscar_por_similitud

- [x] 7.1 Agregar `NoticiaRepository.buscar_por_similitud(query_vec, top_k=5, filtros=None) -> list[tuple[Noticia, float]]`:
  - `SELECT *, embedding <=> :query_vec AS distancia FROM noticias WHERE embedding IS NOT NULL [AND filtros...] ORDER BY distancia ASC LIMIT :top_k`
  - El operador pgvector `<=>` es distancia coseno
  - Soportar `filtros` con keys `clasificacion`, `fuente`, `fecha_desde`, `fecha_hasta`
- [x] 7.2 Tests:
  - `test_buscar_por_similitud_retorna_top_k_ordenado`
  - `test_buscar_por_similitud_filtro_clasificacion`
  - `test_buscar_por_similitud_filtro_rango_fechas`
  - `test_buscar_por_similitud_excluye_sin_embedding`
  - `test_buscar_por_similitud_top_k_mayor_que_universo`

## 8. Conftest / fixtures de tests

- [x] 8.1 Verificar que el fixture `db_session` (o equivalente) corre contra el Postgres con pgvector y que aplica `0002_pgvector` en su setup. Si usa `pytest-postgresql`, configurar la imagen del container a `pgvector/pgvector:pg16`
- [x] 8.2 Confirmar que ninguna parte de los tests actuales depende de las columnas `chroma_id` o `embeddings_ok`. Si encuentra alguna, removerla o adaptarla

## 9. Verificación

- [x] 9.1 `uv run pytest tests/storage/ -v` — todos los tests pasan (los nuevos y los anteriores)
- [x] 9.2 `uv run pytest -v` — toda la suite pasa
- [x] 9.3 `uv run alembic check` — schema en sync con `models.py`
- [x] 9.4 `uv run ruff check femiscraper/storage/ femiscraper/config.py alembic/versions/0002_pgvector.py tests/storage/` — sin errores
- [x] 9.5 `uv run openspec validate add-pgvector-schema --strict` — sigue válido
- [x] 9.6 Validación end-to-end manual:
  - `docker compose down && docker compose up -d postgres`
  - `uv run alembic upgrade head`
  - Verificar via psql que la tabla tiene las columnas de embedding y que la extensión está instalada
