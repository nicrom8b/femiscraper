## 1. Fixture HTML del artículo

- [x] 1.1 Capturar un artículo real de El Submarino y guardarlo en `tests/fixtures/html/elsubmarino/articulo.html`
- [x] 1.2 Verificar que el fixture contiene `h1.post-title` y `div.entry` con párrafos

## 2. Implementación del scraper

- [x] 2.1 Crear `femiscraper/scrapers/elsubmarino.py` con `class ElSubmarinoScraper(BaseScraper)`; `fuente = "elsubmarino"`
- [x] 2.2 Implementar `_url_pagina(self, n: int) -> str`: `f"{BASE_URL}page/{n}/"` (página 1 = URL base sin `/page/1/`)
- [x] 2.3 Implementar `_parsear_fecha_listado(self, article_el) -> date | None`: `span.tie-date` con `dateparser.parse(text, languages=['es'])`. Retornar `None` si falla el parse
- [x] 2.4 Implementar `_links_y_fechas_listado(self, html: str) -> list[tuple[str, date | None]]`: `div.post-listing article.item-list` → `(h2.post-box-title a['href'], fecha)` por cada artículo
- [x] 2.5 Implementar `_parsear_articulo(self, url: str, html: str) -> RawArticle`: título `h1.post-title`, contenido `div.entry > p` (filtrar párrafos vacíos), `contenido_crudo = str(entry_div)`
- [x] 2.6 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]`: paginar hasta 404 (capturar `requests.HTTPError` con status 404); para cada artículo verificar fecha del listado antes de GET; verificar `repo.existe(url)` antes de GET

## 3. Tests unitarios

- [x] 3.1 Crear `tests/scrapers/__init__.py` si no existe
- [x] 3.2 Crear `tests/scrapers/test_elsubmarino.py` con:
  - `test_links_listado`: parsea `listado.html` y retorna URLs + fechas del listado
  - `test_fecha_listado_espanol`: `_parsear_fecha_listado` parsea "12 de marzo de 2025" correctamente
  - `test_parsear_articulo`: parsea `articulo.html` y retorna `RawArticle` con todos los campos
  - `test_stop_en_fecha_limite`: artículo con fecha del listado < `FECHA_LIMITE` no es yieldeado y detiene la paginación

## 4. Test de integración

- [x] 4.1 Agregar test con `responses` + `db_session` que verifica persistencia de un artículo parseado

## 5. Lint y verificación

- [x] 5.1 Correr `uv run ruff check femiscraper/scrapers/elsubmarino.py tests/scrapers/test_elsubmarino.py`
- [x] 5.2 Correr `uv run pytest tests/scrapers/test_elsubmarino.py -v`
