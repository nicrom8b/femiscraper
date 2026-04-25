## Why

Jujuy al Momento es uno de los medios con patrón HTML documentado en `crashscraper-patterns.md` y URL validada (HTTP 200, 125 links detectados el 2026-04-19). El scraper implementa la capacidad `scraping` para este medio, usando JSON-LD como fuente primaria de datos estructurados.

## What Changes

- **`femiscraper/scrapers/jujuyalmomento.py`** — scraper concreto que extiende `BaseScraper`
- **`tests/fixtures/html/jujuyalmomento/articulo.html`** — snapshot HTML de un artículo de muestra
- **`tests/scrapers/test_jujuyalmomento.py`** — tests unitarios de parsing + test de integración con DB real

## Capabilities

### New Capabilities

_(ninguna: implementa la capacidad `scraping` ya especificada en `openspec/specs/scraping.md`)_

### Modified Capabilities

_(ninguna)_

## Impact

- Depende de: `BaseScraper`, `NoticiaRepository` (change `add-core-infrastructure` ✅)
- Requiere: `dateparser` (ya en pyproject.toml), `beautifulsoup4`, `json` stdlib
