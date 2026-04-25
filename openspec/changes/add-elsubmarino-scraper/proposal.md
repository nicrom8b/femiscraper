## Why

El Submarino Jujuy es uno de los medios con patrón HTML documentado en `crashscraper-patterns.md` (URL corregida a `elsubmarinojujuy.com.ar`, validada HTTP 200 el 2026-04-19). Su particularidad es que la fecha está disponible en el **listado** (no requiere GET al artículo para verificar FECHA_LIMITE), lo que lo hace más eficiente en requests.

## What Changes

- **`femiscraper/scrapers/elsubmarino.py`** — scraper concreto que extiende `BaseScraper`
- **`tests/fixtures/html/elsubmarino/articulo.html`** — snapshot HTML de un artículo de muestra
- **`tests/scrapers/test_elsubmarino.py`** — tests unitarios de parsing + test de integración

## Capabilities

### New Capabilities

_(ninguna: implementa la capacidad `scraping` ya especificada en `openspec/specs/scraping.md`)_

### Modified Capabilities

_(ninguna)_

## Impact

- Depende de: `BaseScraper`, `NoticiaRepository` (change `add-core-infrastructure` ✅)
- Requiere: `dateparser` (ya en pyproject.toml) para parsear fechas en español ("12 de marzo de 2025")
