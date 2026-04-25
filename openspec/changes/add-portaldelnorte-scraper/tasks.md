## 1. Verificar paginación y capturar fixture de artículo

- [ ] 1.1 Antes de implementar: hacer GET manual a `https://portaldelnorte.com/category/policiales?page=2` y a `/page/2/` para determinar el tipo de paginación. Documentar el resultado en un comentario en el scraper
- [ ] 1.2 Capturar un artículo real y guardarlo en `tests/fixtures/html/portaldelnorte/articulo.html`
- [ ] 1.3 Verificar selectores en el artículo: ¿hay JSON-LD con `datePublished`? ¿`time[datetime]`? ¿`h1` con título? ¿`div.entry-content`?

## 2. Implementación del scraper

- [ ] 2.1 Crear `femiscraper/scrapers/portaldelnorte.py` con `class PortalDelNorteScraper(BaseScraper)`; `fuente = "portaldelnorte"`
- [ ] 2.2 Implementar `_url_pagina(self, n: int) -> str` según el tipo de paginación confirmado en 1.1
- [ ] 2.3 Implementar `_links_listado(self, html: str) -> list[str]`: `soup.select('div.mvp-post-add-story a')` → deduplicar hrefs absolutos
- [ ] 2.4 Implementar `_parsear_fecha(self, html: str, url: str) -> date | None`: JSON-LD primero; fallback `time[datetime]`; fallback `meta[property="article:published_time"]`; `dateparser` como último recurso
- [ ] 2.5 Implementar `_parsear_articulo(self, url: str, html: str) -> RawArticle | None`: título `h1` (o JSON-LD `headline`); contenido `div.entry-content > p`; fecha con `_parsear_fecha()`
- [ ] 2.6 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]`: paginar, verificar `repo.existe(url)`, verificar `fecha >= self.fecha_limite`

## 3. Tests unitarios

- [ ] 3.1 Crear `tests/scrapers/__init__.py` si no existe
- [ ] 3.2 Crear `tests/scrapers/test_portaldelnorte.py` con:
  - `test_links_listado`: parsea `listado.html` y retorna al menos 1 URL
  - `test_parsear_articulo`: parsea `articulo.html` con todos los campos no nulos
  - `test_parsear_fecha`: extrae fecha correctamente del artículo

## 4. Test de integración

- [ ] 4.1 Agregar test con `responses` + `db_session` verificando persistencia

## 5. Lint y verificación

- [ ] 5.1 Correr `uv run ruff check femiscraper/scrapers/portaldelnorte.py tests/scrapers/test_portaldelnorte.py`
- [ ] 5.2 Correr `uv run pytest tests/scrapers/test_portaldelnorte.py -v`
