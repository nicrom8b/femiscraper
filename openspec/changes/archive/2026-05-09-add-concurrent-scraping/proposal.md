## Why

Con 10 scrapers ejecutándose secuencialmente, cada uno con delays de cortesía de 2–3s por artículo, una corrida completa puede tardar decenas de minutos. Ejecutar los scrapers en paralelo reduce ese tiempo proporcionalmente al número de fuentes, sin cambiar la interfaz del runner ni los scrapers individuales.

## What Changes

- `ScraperRunner` pasa de iteración secuencial a ejecución concurrente usando `ThreadPoolExecutor`
- Se introduce un parámetro `max_workers` configurable (default: cantidad de scrapers, máximo razonable)
- Los `ScrapeStats` por fuente se siguen retornando igual, ahora recolectados de los futures
- La interfaz pública de `ScraperRunner` no cambia

## Capabilities

### New Capabilities

- `concurrent-runner`: Ejecución paralela de scrapers con `ThreadPoolExecutor`, con límite de workers configurable y manejo de errores por future

### Modified Capabilities

<!-- ninguna: la interfaz de scraper-runner no cambia, solo la implementación interna -->

## Impact

- **Archivo modificado**: `femiscraper/scrapers/runner.py` — cambio interno, sin impacto en callers
- **Sin nuevas dependencias**: `concurrent.futures` es stdlib
- **Sin cambios de schema**: no requiere migración Alembic
- **Precaución**: cada scraper usa su propio `requests.Session` — thread-safe por diseño ya que no comparten estado
