## Why

La referencia `openspec/references/crashscraper-patterns.md` documenta patrones HTML capturados en un relevamiento previo a femiscraper (último: 2026-04-18). Los dominios, rutas de sección y estructura del markup de los 10 medios de Jujuy pueden haber cambiado desde entonces. Escribir scrapers antes de verificar la realidad actual garantiza reescribir parsers. Este change valida la superficie HTTP + HTML de las 10 fuentes antes de invertir tiempo en código de parsing, y fija un artefacto reproducible (reporte + snapshots) que guía la planificación del resto de `GUIA-IMPLEMENTACION.md`.

## What Changes

- Agregar script `scripts/validate_sources.py` que hace GET a las 10 URLs de policiales listadas en `specs/scraping.md` con User-Agent de browser, mide HTTP status y tamaño de respuesta, intenta detectar el primer link de artículo del listado, y guarda un snapshot HTML por medio.
- Guardar snapshots en `tests/fixtures/html/<fuente>/listado.html` para reutilización como fixtures de los scrapers posteriores (change `add-<fuente>-scraper`).
- Generar reporte `docs/validacion-fuentes-2026-04-19.md` con matriz `medio × URL probada × HTTP × patrón-aplica × divergencias × fecha`, cubriendo los 10 medios (6 con referencia en crashscraper + 4 sin referencia).
- Completar la sección "Registro de validación de URLs" al final de `openspec/references/crashscraper-patterns.md` con los resultados del run.
- Salida CLI del script: JSON o tabla legible con estado por medio, código de salida `0` si los 10 responden `2xx`, `1` si alguno falla, para encadenable en CI eventualmente.
- No se modifica ningún contrato de spec — es un change de investigación/infraestructura que produce insumos para decisiones del resto de la fase F2.

## Capabilities

### New Capabilities
- `source-validation`: validación automatizada de las fuentes de scraping — verifica disponibilidad HTTP, captura snapshots HTML como fixtures y emite un reporte legible que documenta divergencias respecto a `crashscraper-patterns.md`. Se invoca manualmente al inicio de F2 y antes de cualquier cambio de dominio/sección en las fuentes.

### Modified Capabilities
<!-- Ninguna: los requisitos EARS de scraping.md no cambian. Este change solo produce insumos de decisión. -->

## Impact

- **Código nuevo:** `scripts/validate_sources.py` (standalone, no importa `femiscraper/*` — puede correr antes de que exista la infraestructura del change `add-core-infrastructure`).
- **Fixtures:** `tests/fixtures/html/<fuente>/listado.html` — 10 archivos, consumidos por tests unitarios de scrapers posteriores (REQ-TEST-01).
- **Documentación:** `docs/validacion-fuentes-2026-04-19.md` (nuevo), `openspec/references/crashscraper-patterns.md` (tabla de validación actualizada).
- **Dependencias:** `requests`, `beautifulsoup4` (ya previstas en `pyproject.toml` para el scraper).
- **Red:** hace 10 GETs salientes a medios públicos de Jujuy. Respeta User-Agent browser y un delay corto entre requests para no gatillar rate limit.
- **Sin impacto en:** base de datos, modelo `Noticia`, `BaseScraper`, Alembic, Docker.
- **Riesgo:** si un medio bloquea IPs de datacenter o rotó su estructura por completo, el reporte lo refleja — no es un blocker del change (es justamente el insumo que buscamos).
