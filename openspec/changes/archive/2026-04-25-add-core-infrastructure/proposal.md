## Why

El package `femiscraper/` existe como directorios vacíos; sin la infraestructura central (config, modelos, repositorio, scraper base, Alembic) ningún scraper puede ser implementado ni testeado.
Este change sienta la base que todos los changes de scrapers (#3–#12) y el runner (#13) usarán.

## What Changes

- **`femiscraper/config.py`** — Pydantic Settings (`DB_URL`, `FECHA_LIMITE`, `LOG_LEVEL`, delays)
- **`femiscraper/storage/models.py`** — ORM `Noticia` con todas las columnas F2–F4 según `storage.md`
- **`femiscraper/storage/schemas.py`** — modelos Pydantic para campos JSONB (`Victima`, `Agresor`, `Lugar`)
- **`femiscraper/storage/repository.py`** — `GuardarResult` + `NoticiaRepository` con todos los métodos F2–F6
- **`femiscraper/storage/db.py`** — `engine`, `SessionLocal`, `get_session()`
- **`femiscraper/scrapers/base.py`** — `RawArticle` dataclass + `BaseScraper` ABC (inyectable por constructor)
- **`alembic/env.py`** — configurado para leer `DB_URL` de `femiscraper.config.settings`
- **`alembic/versions/0001_initial.py`** — migración inicial: tabla `noticias` + 3 enums + 7 índices
- **`tests/conftest.py`** — fixture de sesión DB real (`pytest-postgresql`), factory de `RawArticle`
- **`tests/storage/test_repository.py`** — tests de `guardar` / `existe` / deduplicación sobre DB real

## Capabilities
 
### New Capabilities

_(ninguna: las capacidades `scraping` y `storage` ya están especificadas en `openspec/specs/scraping.md` y `openspec/specs/storage.md` respectivamente — este change las implementa, no las define)_

### Modified Capabilities

_(ninguna: los requisitos no cambian — la implementación sigue los specs existentes sin desviaciones)_

## Impact

- **Depende de:** Docker Compose con Postgres arriba (`docker compose up -d postgres`)
- **Necesario para:** todos los scrapers individuales (changes #3–#12) y el runner (#13)
- **Dependencias Python nuevas a instalar:** ya declaradas en `pyproject.toml` — solo hace falta `uv sync`
- **Alembic:** primer uso — crea el schema desde cero; no hay datos previos que migrar
