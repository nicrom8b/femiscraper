## 1. Fixture HTML del artículo

- [ ] 1.1 Capturar un artículo real de Jujuy al Momento con `scripts/validate_sources.py` o `requests` manual y guardarlo en `tests/fixtures/html/jujuyalmomento/articulo.html`
- [ ] 1.2 Verificar que el fixture contiene el tag `<script type="application/ld+json">` con `@type: NewsArticle`, `headline`, `datePublished` y `articleBody`

## 2. Implementación del scraper

- [ ] 2.1 Crear `femiscraper/scrapers/jujuyalmomento.py` con `class JujuyAlMomentoScraper(BaseScraper)`; `fuente = "jujuyalmomento"`
- [ ] 2.2 Implementar `_url_pagina(self, n: int) -> str`: página 1 = URL base, resto = `?page=N`
- [ ] 2.3 Implementar `_links_listado(self, html: str) -> list[str]`: `soup.select('a[href*="-n"]')` deduplicados con `dict.fromkeys()`
- [ ] 2.4 Implementar `_parsear_json_ld(self, html: str) -> dict | None`: manejar JSON-LD como lista o dict; retornar el item con `@type == 'NewsArticle'` o `None`
- [ ] 2.5 Implementar `_parsear_articulo(self, url: str, html: str) -> RawArticle | None`: usar JSON-LD para `titulo`, `fecha` (`datePublished`), `contenido` (`articleBody`); `contenido_crudo` desde `article.article-body` o `div.article-content`; retornar `None` si JSON-LD inválido
- [ ] 2.6 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]`: paginar con `_url_pagina`, filtrar links, verificar `repo.existe(url)` antes de GET, verificar `fecha >= self.fecha_limite`, yield artículos válidos; parar al encontrar artículo fuera de rango

## 3. Tests unitarios

- [ ] 3.1 Crear `tests/scrapers/__init__.py` si no existe
- [ ] 3.2 Crear `tests/scrapers/test_jujuyalmomento.py` con:
  - `test_links_listado`: parsea `listado.html` y retorna al menos 1 URL con `-n` en el path
  - `test_parsear_articulo`: parsea `articulo.html` y retorna `RawArticle` con todos los campos no nulos
  - `test_json_ld_lista`: `_parsear_json_ld` maneja JSON-LD como lista `[{...}, {"@type": "NewsArticle", ...}]`
  - `test_fecha_limite`: artículo con fecha < `FECHA_LIMITE` retorna `None` en `_parsear_articulo`

## 4. Test de integración

- [ ] 4.1 Agregar a `test_jujuyalmomento.py` un test que usa `responses` para mockear HTTP y `db_session` para verificar que `guardar()` persiste el artículo parseado del fixture

## 5. Lint y verificación

- [ ] 5.1 Correr `uv run ruff check femiscraper/scrapers/jujuyalmomento.py tests/scrapers/test_jujuyalmomento.py`
- [ ] 5.2 Correr `uv run pytest tests/scrapers/test_jujuyalmomento.py -v` — todos los tests pasan
