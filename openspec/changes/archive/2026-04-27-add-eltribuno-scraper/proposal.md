## Why

El Tribuno Jujuy es uno de los diarios más relevantes de la provincia para el corpus de femicidios.
Su patrón HTML está documentado en `crashscraper-patterns.md` y fue validado el 2026-04-19
(`validate-sources`): responde HTTP 200, expone 17 artículos en la sección policiales,
y el patrón de crashscraper aplica sin divergencias.

Sin este scraper el corpus no puede incluir noticias de El Tribuno,
que cubre policiales con regularidad y es fuente clave para el contra-datos de Jujuy.

## What Changes

- **`femiscraper/scrapers/eltribuno.py`** — `ElTribunoScraper(BaseScraper)` que implementa `scrape()` como generator, con paginación numérica (`/jujuy/policiales/N`) y fecha extraída de la URL del artículo
- **`tests/scrapers/test_eltribuno.py`** — tests unitarios de parsing de listado y artículo (con fecha desde URL), más test de integración con DB real
- **`tests/fixtures/html/eltribuno/listado.html`** — ya existe (snapshot de validate-sources); se agrega `articulo.html` con un artículo de muestra

## Capabilities

### New Capabilities

_(ninguna: la capacidad `scraping` ya está especificada en `openspec/specs/scraping.md` — este change implementa el scraper de eltribuno siguiendo esa spec)_

### Modified Capabilities

_(ninguna: los requisitos no cambian)_

## Impact

- **Depende de:** `add-core-infrastructure` (BaseScraper, RawArticle, NoticiaRepository, conftest.py con fixture db_session)
- **Necesario para:** corpus completo F2 — El Tribuno es fuente primaria
- **Dependencias Python nuevas:** ninguna (beautifulsoup4, requests, dateutil ya instalados)
- **Sin cambios de schema:** no requiere migración Alembic
