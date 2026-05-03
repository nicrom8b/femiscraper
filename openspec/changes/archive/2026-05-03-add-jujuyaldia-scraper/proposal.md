## Why

Jujuy al Día es uno de los 4 medios sin referencia en `crashscraper-patterns.md`. Requiere User-Agent browser en todos los requests (REQ-SCR-04 — bloquea bots). La URL fue validada HTTP 200 el 2026-04-19 con User-Agent browser. Paginación WordPress estándar `/page/N/` confirmada. La fecha está en la URL (`/YYYY/MM/DD/slug/`), el JSON-LD está vacío.

## What Changes

- **`femiscraper/scrapers/jujuyaldia.py`** — scraper concreto con User-Agent browser obligatorio
- **`tests/fixtures/html/jujuyaldia/articulo.html`** — snapshot HTML de un artículo de muestra
- **`tests/scrapers/test_jujuyaldia.py`** — tests unitarios de parsing + test de integración

## Capabilities

### New Capabilities

_(ninguna: implementa la capacidad `scraping` ya especificada en `openspec/specs/scraping.md`)_

### Modified Capabilities

_(ninguna)_

## Impact

- Depende de: `BaseScraper`, `NoticiaRepository` (change `add-core-infrastructure` ✅)
- **User-Agent browser obligatorio** — instanciar `JujuyAldiaScraper` con `DEFAULT_USER_AGENT` (ya definido en `base.py`)
- JSON-LD vacío — parsear título, contenido y fecha directamente del HTML
- Fecha extraíble de la URL: `/YYYY/MM/DD/slug/` sin necesidad de parsear HTML
