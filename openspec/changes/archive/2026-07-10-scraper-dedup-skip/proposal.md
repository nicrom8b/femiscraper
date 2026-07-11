## Why

`ScraperRunner._scrape_into` invoca `scraper.scrape()` sin argumentos, tal como documenta hoy `openspec/specs/scraping.md`. Sin embargo, 7 de los 10 scrapers (`eltribuno`, `jujuyalmomento`, `elsubmarino`, `pregon`, `jujuynoticias`, `portaldelnorte`, `jujuyaldia`) ya implementan un parámetro opcional `repo` en `scrape()` para saltear artículos ya guardados sin volver a descargar el detalle — parámetro que nunca se invoca porque el spec y el runner no lo contemplan. `todojujuy` va más lejos: espera `repo` en el `__init__`, incompatible con que `ScraperRunner` construye todos los scrapers antes de que exista ninguna sesión/repo (cada uno corre en su propio thread con su propia sesión). `somosjujuy` y `quepasajujuy` no tienen ningún mecanismo de skip.

El resultado observado: una re-ejecución incremental de `scrape --all` (o del stage `scrape` de `ingest`) vuelve a descargar el detalle completo de **cada artículo histórico** de cada fuente hasta cruzar `FECHA_LIMITE`, en vez de solo los artículos nuevos — con los delays configurados (`DELAY_ARTICULO=2.0s`, `DELAY_PAGINA=3.0s`) esto puede tomar 20+ minutos en fuentes con cientos de artículos ya guardados, en cada corrida, indefinidamente.

## What Changes

- `openspec/specs/scraping.md`: documentar `repo: NoticiaRepository | None = None` como parámetro oficial de `BaseScraper.scrape()`, y actualizar el pseudocódigo de referencia del runner para pasarlo.
- `femiscraper/scrapers/runner.py`: `_scrape_into` pasa `repo=repo` a `scraper.scrape(repo=repo)` — el repo ya está disponible en ese scope, no requiere cambios de arquitectura.
- `femiscraper/scrapers/todojujuy.py`: migrar `repo` de parámetro de `__init__` a parámetro de `scrape()`, alineado con el resto de los scrapers. **BREAKING** (para quien instancie `TodoJujuyScraper(repo=...)` directamente — solo usado en tests internos).
- `femiscraper/scrapers/somosjujuy.py` y `femiscraper/scrapers/quepasajujuy.py`: agregar el mismo chequeo de skip temprano (`if repo is not None and repo.existe(url): continue`) antes de descargar el detalle de cada artículo.
- Actualizar `tests/scrapers/test_todojujuy.py` para el nuevo signature de `TodoJujuyScraper` (repo se pasa a `.scrape()`, no al constructor).

## Capabilities

### New Capabilities

(ninguna — es una corrección de wiring sobre una capability existente)

### Modified Capabilities

- `scraping`: `BaseScraper.scrape()` gana el parámetro opcional `repo` como parte del contrato oficial, y el runner lo pasa siempre que esté disponible.

## Impact

- **Modificado**: `femiscraper/scrapers/runner.py`, `femiscraper/scrapers/todojujuy.py`, `femiscraper/scrapers/somosjujuy.py`, `femiscraper/scrapers/quepasajujuy.py`, `openspec/specs/scraping.md`
- **Tests modificados**: `tests/scrapers/test_todojujuy.py` (nuevo signature)
- **Tests nuevos**: casos de skip temprano para `somosjujuy` y `quepasajujuy` (unit, con `repo` fake)
- **Sin migraciones Alembic, sin nuevas dependencias**
- **Beneficio**: re-scrapes incrementales (`scrape --all`, y el stage `scrape` de `ingest`) pasan de re-descargar todo el historial a solo los artículos nuevos desde la última corrida — reduce drásticamente el tiempo de `ingest` en cron.
