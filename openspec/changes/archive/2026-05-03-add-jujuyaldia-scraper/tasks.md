## 1. Fixture HTML del artículo

- [x] 1.1 Capturar un artículo real de Jujuy al Día con User-Agent browser y guardarlo en `tests/fixtures/html/jujuyaldia/articulo.html`
- [x] 1.2 Verificar que el fixture tiene URL con formato `/YYYY/MM/DD/slug/`, `h1.entry-title` (o `h1`) y `div.entry-content`

## 2. Implementación del scraper

- [x] 2.1 Crear `femiscraper/scrapers/jujuyaldia.py` con `class JujuyAlDiaScraper(BaseScraper)`; `fuente = "jujuyaldia"`. El UA browser ya es el default de `BaseScraper` — no sobreescribir
- [x] 2.2 Implementar `_url_pagina(self, n: int) -> str`: página 1 = URL base; resto = `f"{BASE_URL}page/{n}/"`
- [x] 2.3 Implementar `_fecha_desde_url(self, url: str) -> date | None`: extraer `YYYY/MM/DD` del path; retornar `None` si el formato no coincide
- [x] 2.4 Implementar `_links_listado(self, html: str) -> list[str]`: `soup.select('article.l-post.small-post a')` filtrado a links con `/YYYY/MM/DD/` en el path
- [x] 2.5 Implementar `_parsear_articulo(self, url: str, html: str) -> RawArticle`: título `h1.entry-title` o `h1`; contenido `div.entry-content > p`; `contenido_crudo = str(content_div)`; fecha desde `_fecha_desde_url(url)`
- [x] 2.6 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]`: paginar con `/page/N/`; verificar `_fecha_desde_url(url) >= self.fecha_limite` antes de GET; verificar `repo.existe(url)` antes de GET; parar cuando página devuelve 404 o está vacía

## 3. Tests unitarios

- [x] 3.1 Crear `tests/scrapers/__init__.py` si no existe
- [x] 3.2 Crear `tests/scrapers/test_jujuyaldia.py` con:
  - `test_links_listado`: parsea `listado.html` y retorna URLs con `/YYYY/MM/DD/` en el path
  - `test_fecha_desde_url`: `_fecha_desde_url("https://www.jujuyaldia.com.ar/2025/03/15/nota/")` → `date(2025, 3, 15)`
  - `test_fecha_desde_url_invalida`: URL sin fecha → `None`
  - `test_parsear_articulo`: parsea `articulo.html` con todos los campos no nulos
  - `test_stop_en_fecha_limite`: URL con fecha < `FECHA_LIMITE` no es yieldeada

## 4. Test de integración

- [x] 4.1 Agregar test con `responses` + `db_session` verificando persistencia; el mock de `responses` debe incluir User-Agent browser en los headers esperados

## 5. Lint y verificación

- [x] 5.1 Correr `uv run ruff check femiscraper/scrapers/jujuyaldia.py tests/scrapers/test_jujuyaldia.py`
- [x] 5.2 Correr `uv run pytest tests/scrapers/test_jujuyaldia.py -v`
