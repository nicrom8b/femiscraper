## 1. Pipeline (cleaner + normalizer)

- [x] 1.1 Crear `femiscraper/pipeline/__init__.py` vacío
- [x] 1.2 Implementar `femiscraper/pipeline/cleaner.py` con `clean_text(text: str) -> str` (elimina HTML residual con BeautifulSoup o html.parser, decodifica entidades, normaliza espacios)
- [x] 1.3 Implementar `femiscraper/pipeline/normalizer.py` con `normalize_date(fecha: date | None, fecha_limite: date) -> date | None`
- [x] 1.4 Escribir tests para `clean_text()` en `tests/pipeline/test_cleaner.py`
- [x] 1.5 Escribir tests para `normalize_date()` en `tests/pipeline/test_normalizer.py`

## 2. ScraperRunner

- [x] 2.1 Definir dataclass `ScrapeStats(fuente, guardadas, duplicadas, invalidas)` en `femiscraper/scrapers/runner.py`
- [x] 2.2 Implementar `ScraperRunner` que recibe `list[BaseScraper]` y `NoticiaRepository`, itera scrapers, aplica `clean_text` + `normalize_date` + `repo.guardar()`, y acumula `ScrapeStats`
- [x] 2.3 Envolver cada scraper en try/except para que un fallo no detenga los demás
- [x] 2.4 Escribir tests para `ScraperRunner` en `tests/scrapers/test_runner.py` (usar scrapers mock, verificar conteo correcto de guardadas/duplicadas/inválidas)

## 3. CLI

- [x] 3.1 Crear `femiscraper/main.py` con `argparse`: subcomando `scrape` (flags `--fuente` y `--all` mutuamente excluyentes) y subcomando `stats`
- [x] 3.2 Implementar `cmd_scrape()`: instancia los scrapers disponibles según `--fuente` o `--all`, construye `NoticiaRepository` con sesión DB, ejecuta `ScraperRunner.run()`, imprime resumen de `ScrapeStats`
- [x] 3.3 Implementar `cmd_stats()`: consulta la BD y muestra tabla `fuente | total | oldest | newest` ordenada por total DESC
- [x] 3.4 Manejar fuente desconocida: imprimir error con lista de IDs válidos y salir con código no-cero
- [x] 3.5 Verificar `python -m femiscraper.main --help` funciona correctamente

## 4. Validación end-to-end

- [x] 4.1 Ejecutar `uv run python -m femiscraper.main scrape --fuente somosjujuy` contra Postgres real y verificar artículos guardados
- [x] 4.2 Re-ejecutar mismo comando y verificar `stats.duplicadas > 0`, `stats.guardadas == 0`
- [x] 4.3 Ejecutar los queries de validación F2:
  - `SELECT fuente, COUNT(*) AS total, MIN(fecha) AS oldest, MAX(fecha) AS newest FROM noticias GROUP BY fuente ORDER BY total DESC;`
  - `SELECT COUNT(*) FROM noticias WHERE fecha < '2025-01-01';` — debe ser 0
  - `SELECT COUNT(*) FILTER (WHERE titulo = '') AS sin_titulo, COUNT(*) FILTER (WHERE contenido = '') AS sin_contenido, COUNT(*) FILTER (WHERE fecha IS NULL) AS sin_fecha FROM noticias;` — todos deben ser 0
- [x] 4.4 Ejecutar `uv run python -m femiscraper.main stats` y verificar output correcto
- [x] 4.5 Ejecutar `uv run pytest` completo y verificar que todos los tests pasan
