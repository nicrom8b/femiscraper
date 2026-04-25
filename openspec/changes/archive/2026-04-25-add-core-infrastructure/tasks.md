## 1. Config y dependencias

- [x] 1.1 Verificar que todas las dependencias están en `pyproject.toml` (requests, beautifulsoup4, sqlalchemy, psycopg[binary], alembic, pydantic, pydantic-settings, loguru, python-dateutil, dateparser; dev: pytest, pytest-postgresql, responses, ruff)
- [x] 1.2 Correr `uv sync` y confirmar que el virtualenv resuelve sin errores
- [x] 1.3 Crear `femiscraper/config.py` con `Settings(BaseSettings)`: `DB_URL`, `FECHA_LIMITE`, `LOG_LEVEL`, `DELAY_ARTICULO`, `DELAY_PAGINA`; `model_config = SettingsConfigDict(env_file=".env")`
- [x] 1.4 Crear `.env` desde `.env.example` si no existe (`cp .env.example .env`)

## 2. Storage — modelos y schemas

- [x] 2.1 Crear `femiscraper/storage/models.py` con `Base(DeclarativeBase)` y `Noticia` con todas las columnas F2–F4 del spec `storage.md`
- [x] 2.2 Crear `femiscraper/storage/schemas.py` con modelos Pydantic `Victima`, `Agresor`, `Lugar`
- [x] 2.3 Crear `femiscraper/storage/db.py` con `engine`, `SessionLocal` (`expire_on_commit=False`), `get_session()`; `engine` lee `settings.DB_URL` con `pool_pre_ping=True`

## 3. Alembic

- [x] 3.1 Levantar Postgres: `docker compose up -d postgres` y esperar `healthy`
- [x] 3.2 Editar `alembic/env.py` para importar `from femiscraper.config import settings` y usar `settings.DB_URL` como `sqlalchemy.url` tanto en modo online como offline
- [x] 3.3 Crear `alembic/versions/0001_initial.py` manualmente: `upgrade()` crea los 3 enums con `op.execute("CREATE TYPE ...")` y luego la tabla `noticias` con los 7 índices; `downgrade()` hace `DROP TABLE noticias` + `DROP TYPE` × 3 en orden inverso
- [x] 3.4 Correr `uv run alembic upgrade head` y verificar con `\d noticias` en psql que el schema es correcto

## 4. Repository

- [x] 4.1 Crear `femiscraper/storage/repository.py` con `GuardarResult(str, Enum)` y clase `NoticiaRepository(session: Session)` con todos los métodos declarados en `storage.md` (F2: `existe`, `guardar`; F3: `sin_clasificar`, `actualizar_clasificacion`, `actualizar_entidades`, `actualizar_contexto_ufem`; F4: `sin_embedding`, `marcar_embedding_ok`; F5/F6: `por_fuente`, `por_departamento`, `por_rango_fechas`, `femicidios_confirmados`, `buscar_texto`)
- [x] 4.2 `guardar()` verifica existencia por URL antes de `INSERT` (REQ-STR-01); retorna `(GUARDADA, Noticia)`, `(DUPLICADA, None)` o `(INVALIDA, None)`; setea `clasificacion="sin_clasificar"` y `embeddings_ok=False` (REQ-STR-02)

## 5. Base scraper

- [x] 5.1 Crear `femiscraper/scrapers/base.py` con `RawArticle` dataclass (url, titulo, contenido, contenido_crudo, fecha, fuente) y `BaseScraper(ABC)` exactamente como define `scraping.md`: constructor inyectable, `fuente` property, `scrape()` generator, `_get()` con retry backoff `[5s, 15s, 45s]` + jitter
- [x] 5.2 Verificar que `BaseScraper` usa `requests.Session` reutilizable con el `User-Agent` del constructor

## 6. Tests

- [x] 6.1 Crear `tests/conftest.py` con fixture `db_session` (scope `function`) que entregue una `Session` de SQLAlchemy conectada a Postgres real (via `pytest-postgresql` o variable de entorno `DB_URL`), y factory `make_raw_article(**overrides)` que construya `RawArticle` válidos
- [x] 6.2 Crear `tests/storage/test_repository.py` con:
  - test SCENARIO-01: `guardar()` artículo nuevo retorna `(GUARDADA, noticia)` con `clasificacion="sin_clasificar"` y `embeddings_ok=False`
  - test SCENARIO-02: segunda llamada con misma URL retorna `(DUPLICADA, None)` sin incrementar conteo
  - test `existe()`: retorna `True` para URL guardada, `False` para URL nueva
- [x] 6.3 Correr `uv run pytest tests/storage/ -v` y confirmar que todos los tests pasan

## 7. Documentación — CLAUDE.md

- [x] 7.1 Actualizar `CLAUDE.md` para reflejar cómo trabajar con el proyecto una vez instalada la infraestructura: cómo levantar Postgres (`docker compose up -d postgres`), cómo aplicar migraciones (`uv run alembic upgrade head`), cómo correr los tests (`uv run pytest`), y cómo usar `uv run` vs Docker para desarrollo diario

## 8. Lint y verificación final

- [x] 8.1 Correr `uv run ruff check femiscraper/ tests/` y corregir todos los errores
- [x] 8.2 Confirmar `uv run alembic check` sin diferencias detectadas (schema en sync con models.py)
- [x] 8.3 Verificar que `femiscraper/pipeline/__init__.py` y `femiscraper/__init__.py` no requieren cambios (módulos vacíos por ahora)
