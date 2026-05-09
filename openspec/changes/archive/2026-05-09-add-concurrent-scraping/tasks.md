## 1. Refactor ScraperRunner

- [x] 1.1 Agregar parámetro `max_workers: int | None = None` al constructor de `ScraperRunner` (default: `None` → usar `len(scrapers)`)
- [x] 1.2 Reemplazar el loop secuencial en `run()` por `ThreadPoolExecutor` con `as_completed()`
- [x] 1.3 Crear una función interna `_run_scraper(scraper, session_factory)` que abra su propia sesión SQLAlchemy, instancie `NoticiaRepository`, ejecute el scraper y retorne `ScrapeStats`
- [x] 1.4 Envolver cada future en try/except: si lanza excepción, loguear y retornar `ScrapeStats` con ceros para esa fuente
- [x] 1.5 Verificar que la firma pública de `run()` no cambia: sigue retornando `list[ScrapeStats]`

## 2. Sesión por thread

- [x] 2.1 Modificar la forma en que `ScraperRunner` recibe acceso a la BD: pasar `session_factory` (callable) en vez de una sesión única, para que cada thread pueda crear la suya
- [x] 2.2 Actualizar `cmd_scrape()` en `main.py` para pasar `session_factory` al runner en vez de una sesión abierta

## 3. Tests

- [x] 3.1 Actualizar `tests/scrapers/test_runner.py`: verificar que con `max_workers=2` y 4 scrapers mock, los resultados siguen siendo correctos
- [x] 3.2 Agregar test que verifica que un scraper que lanza excepción retorna `ScrapeStats` con ceros sin afectar los demás
- [x] 3.3 Ejecutar `uv run pytest tests/scrapers/test_runner.py -v` y verificar que todos los tests pasan

## 4. Validación

- [x] 4.1 Ejecutar `uv run python -m femiscraper.main scrape --all` y verificar que los 10 scrapers corren en paralelo (observable en logs con timestamps solapados)
- [x] 4.2 Comparar tiempo de corrida completa antes y después del cambio (debería ser ~10x más rápido en el peor caso)
- [x] 4.3 Ejecutar `uv run pytest` completo y verificar que no hay regresiones
