## 1. ScraperRunner pasa repo a scrape()

- [x] 1.1 Test en `tests/scrapers/test_runner.py`: el mock scraper recibe `scrape(repo=repo)` (assert vía `scraper.scrape.assert_called_once_with(repo=repo)` o equivalente)
- [x] 1.2 Correr — falla
- [x] 1.3 Modificar `femiscraper/scrapers/runner.py::_scrape_into` para llamar `scraper.scrape(repo=repo)`
- [x] 1.4 Correr — verde, sin regresión en el resto de `test_runner.py`

## 2. Migrar TodoJujuyScraper de __init__ a scrape(repo=...)

- [x] 2.1 Actualizar `tests/scrapers/test_todojujuy.py`: fixture `scraper` construye `TodoJujuyScraper(fecha_limite=...)` sin `repo`; los tests que necesitan skip llaman `scraper.scrape(repo=repo_mock)` directamente
- [x] 2.2 Correr — fallan (signature vieja)
- [x] 2.3 Modificar `femiscraper/scrapers/todojujuy.py`: quitar `repo` de `__init__`, agregar `repo: "NoticiaRepository | None" = None` a `scrape()`, usar el parámetro local en vez de `self._repo`
- [x] 2.4 Correr — verdes

## 3. Agregar skip temprano a SomosJujuyScraper y QuePasaJujuyScraper

- [x] 3.1 Tests nuevos en `tests/scrapers/test_somosjujuy.py` y `tests/scrapers/test_quepasajujuy.py`: con `repo` fake cuyo `existe()` devuelve `True` para una URL del listado, esa URL no dispara un segundo GET (detalle) y no se yieldea
- [x] 3.2 Correr — fallan
- [x] 3.3 Implementar `repo: "NoticiaRepository | None" = None` + chequeo `if repo is not None and repo.existe(url): continue` en `scrape()` de ambos scrapers, antes del GET de detalle
- [x] 3.4 Correr — verdes

## 4. Verificación completa y specs

- [x] 4.1 `uv run ruff check femiscraper/ tests/` — sin errores
- [x] 4.2 `uv run pytest -m "not slow"` — suite completa sin regresión (293 passed)
- [x] 4.3 Smoke test: `uv run python -m femiscraper.main scrape --fuente todojujuy` corrido dos veces seguidas — 1ra corrida: 204 guardadas en ~10min (contenido genuinamente nuevo, sin GETs de detalle desperdiciados); 2da corrida: 0 guardadas/0 duplicadas/0 inválidas en ~30s (corta en la primera página, ya toda conocida)
