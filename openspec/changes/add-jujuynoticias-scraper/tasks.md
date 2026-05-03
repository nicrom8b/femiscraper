## 1. Preparación y fixtures

- [x] 1.1 Verificar paginación estática: `/page/N/` no funciona (server cierra conexión). Fallback implementado: WP REST API `?search=policial&per_page=100&page=N` — 134 posts, 2 páginas
- [x] 1.2 Capturar `tests/fixtures/html/jujuynoticias/articulo.html`
- [x] 1.3 Inspeccionar `articulo.html`: sin JSON-LD NewsArticle; contenido en `div.vw-post-content p`; título en `h1.vw-post-title`

## 2. Implementación del scraper

- [x] 2.1 Crear `femiscraper/scrapers/jujuynoticias.py` con `JujuyNoticiasScraper(BaseScraper)`
- [x] 2.2 Paginación via WP REST API con `X-WP-TotalPages` — stop en 400 o lista vacía
- [x] 2.3 Fecha extraída de `post["date"][:10]` (ISO en la respuesta JSON)
- [x] 2.4 `_parsear_articulo_desde_html(url, fecha, html)` — testeable sin HTTP mock
- [x] 2.5 `scrape(self, repo=None)` como generator con `repo.existe()` antes del GET

## 3. Tests unitarios

- [x] 3.1 Crear `tests/scrapers/test_jujuynoticias.py`
- [x] 3.2 `test_parsear_listado_extrae_urls_y_fechas` — valida fixture con selector `div.vw-post-box a.vw-post-box__link` y regex de fecha en URL
- [x] 3.3 (incluido en 3.2) `test_parsear_articulo_produce_raw_article` — parsea `articulo.html`
- [x] 3.4 (incluido en 3.1) `test_scrape_es_generator` — `inspect.isgeneratorfunction`

## 4. Test de integración con DB real

- [x] 4.1 `test_integracion_guardar_y_deduplicar` con `responses` + `db_session`

## 5. Verificación final

- [x] 5.1 `uv run pytest tests/scrapers/test_jujuynoticias.py -v` — 4/4 passed
- [x] 5.2 `uv run ruff check` — sin errores
- [x] 5.3 `inspect.isgeneratorfunction(JujuyNoticiasScraper.scrape)` — True (test incluido)
- [x] 5.4 REQ-SCR-02 verificado via integración test con `repo.existe()`
