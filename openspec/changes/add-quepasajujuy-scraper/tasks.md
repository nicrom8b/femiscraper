## 1. Fixture de artículo individual

- [x] 1.1 Obtener HTML de un artículo real de Qué Pasa Jujuy (sección policiales) y guardarlo en `tests/fixtures/html/quepasajujuy/articulo.html`
- [x] 1.2 Inspeccionar el HTML del artículo para confirmar: selector de contenido (`div.content.vsmcontent`), `<time>` sin datetime attr (formato "19 Abr 2026"), sin `meta article:published_time`
- [x] 1.3 Confirmar el mecanismo de paginación del listado: `?page=N` funciona — 21 artículos por página

## 2. Implementar el scraper

- [x] 2.1 Crear `femiscraper/scrapers/quepasajujuy.py` con la clase `QuePasaJujuyScraper(BaseScraper)`
- [x] 2.2 Implementar método `_parse_listado(html: str) -> list[str]`
- [x] 2.3 Implementar método `_parse_articulo(url: str, html: str) -> RawArticle | None`
- [x] 2.4 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]` (generator)

## 3. Tests unitarios

- [x] 3.1 Crear `tests/scrapers/test_quepasajujuy.py`
- [x] 3.2 Test unitario `test_parse_listado_fixture`
- [x] 3.3 Test unitario `test_parse_articulo_fixture`
- [x] 3.4 Test unitario `test_parsear_fecha`

## 4. Test de integración con DB real

- [x] 4.1 `test_integracion_guardar_y_deduplicar` con `responses` + `db_session`

## 5. Lint y verificación final

- [x] 5.1 Correr `uv run ruff check` — sin errores
- [x] 5.2 Correr `uv run pytest tests/scrapers/test_quepasajujuy.py -v` — 4/4 passed
- [x] 5.3 `QuePasaJujuyScraper` exportado desde `femiscraper/scrapers/__init__.py`
