## Why

Qué Pasa Jujuy (`quepasajujuy.com.ar`) es uno de los 10 medios digitales jujuños listados en `scraping.md`. Sin su scraper el corpus queda incompleto y la comparabilidad entre fuentes se rompe. La sección de policiales está identificada y validada (change `validate-sources`). El HTML snapshot en `tests/fixtures/html/quepasajujuy/listado.html` confirma la estructura del listado. Es el cuarto scraper "sin referencia crashscraper" — se implementa inspeccionando el fixture directamente.

## What Changes

- **`femiscraper/scrapers/quepasajujuy.py`** — `QuePasaJujuyScraper` que extiende `BaseScraper`: recorre `https://www.quepasajujuy.com.ar/category/policiales` paginando con `?page=N`, extrae artículos usando el selector `article.item.news.withlink`, y parsea cada artículo resolviendo URL relativa a absoluta (`/policiales/slug/` → `https://www.quepasajujuy.com.ar/policiales/slug/`).
- **`tests/scrapers/test_quepasajujuy.py`** — tests unitarios del parsing de listado y artículo (con HTML snapshot), más test de integración con DB real.
- **`tests/fixtures/html/quepasajujuy/`** — fixture de listado ya existente; se agrega fixture de artículo individual.

## Capabilities

### New Capabilities

_(ninguna: la capacidad `scraping` ya está especificada en `openspec/specs/scraping.md` — este change la implementa para la fuente `quepasajujuy`, no la redefine)_

### Modified Capabilities

_(ninguna: los requisitos no cambian)_

## Impact

- **Depende de:** `add-core-infrastructure` (archivado) — `BaseScraper`, `RawArticle`, `NoticiaRepository` y `conftest.py` ya deben estar implementados
- **No bloquea a:** ningún otro change (scrapers son independientes entre sí)
- **Dependencias Python:** ninguna nueva — todas ya en `pyproject.toml`
- **Schema DB:** sin cambios — usa el schema existente de `noticias`
- **Nota de paginación:** el snapshot muestra 5 artículos en una sola página; se desconoce el mecanismo exacto. El scraper prueba `?page=2` y detiene la paginación cuando la página no aporta artículos nuevos o cuando encuentra un artículo con `fecha < FECHA_LIMITE`
