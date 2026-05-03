## Why

Portal del Norte es uno de los 4 medios sin referencia en `crashscraper-patterns.md`, con URL validada HTTP 200 el 2026-04-19. La estructura HTML se infirió del snapshot en `tests/fixtures/html/portaldelnorte/listado.html`. La paginación es el único punto incierto — debe verificarse con un GET real antes de implementar.

## What Changes

- **`femiscraper/scrapers/portaldelnorte.py`** — scraper concreto que extiende `BaseScraper`
- **`tests/fixtures/html/portaldelnorte/articulo.html`** — snapshot HTML de un artículo de muestra (capturar antes de implementar)
- **`tests/scrapers/test_portaldelnorte.py`** — tests unitarios de parsing + test de integración

## Capabilities

### New Capabilities

_(ninguna: implementa la capacidad `scraping` ya especificada en `openspec/specs/scraping.md`)_

### Modified Capabilities

_(ninguna)_

## Impact

- Depende de: `BaseScraper`, `NoticiaRepository` (change `add-core-infrastructure` ✅)
- La paginación debe verificarse antes de implementar: probar `?page=2` manualmente
- Fecha no disponible en JSON-LD del listado — debe extraerse del artículo individual
