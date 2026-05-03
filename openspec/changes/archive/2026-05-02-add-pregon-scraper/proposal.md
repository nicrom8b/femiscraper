## Why

Pregón es el medio más complejo del corpus: su paginación no es HTML estándar sino un endpoint AJAX (`CalledConsultasExternas.php`) que requiere POST con los IDs ya procesados. La URL `/Policial` (con mayúscula) fue validada HTTP 200 el 2026-04-19 con 5 links detectados en la página inicial.

## What Changes

- **`femiscraper/scrapers/pregon.py`** — scraper concreto que extiende `BaseScraper`; incluye lógica de paginación AJAX
- **`tests/fixtures/html/pregon/articulo.html`** — snapshot HTML de un artículo de muestra
- **`tests/scrapers/test_pregon.py`** — tests unitarios de parsing + construcción de payload AJAX + test de integración

## Capabilities

### New Capabilities

_(ninguna: implementa la capacidad `scraping` ya especificada en `openspec/specs/scraping.md`)_

### Modified Capabilities

_(ninguna)_

## Impact

- Depende de: `BaseScraper`, `NoticiaRepository` (change `add-core-infrastructure` ✅)
- La paginación AJAX requiere `requests.Session.post()` (ya disponible en `BaseScraper._session`)
- Formato de fecha no estándar: DD-MM-YYYY en JSON-LD (todos los demás usan ISO o fecha en URL)
