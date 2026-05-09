## Why

Los 10 scrapers están implementados individualmente pero no existe ningún componente que los orqueste, ni pipeline de limpieza/normalización, ni CLI operativa. Sin esto, el sistema no puede ejecutarse end-to-end y no se puede validar el criterio de éxito F2 del trabajo final.

## What Changes

- Nuevo módulo `femiscraper/scrapers/runner.py` con `ScraperRunner` que instancia y ejecuta los 10 scrapers
- Nuevo módulo `femiscraper/pipeline/cleaner.py` con `clean_text()` para remover HTML residual y normalizar encoding
- Nuevo módulo `femiscraper/pipeline/normalizer.py` con `normalize_date()` para unificar formatos de fecha por fuente
- CLI operativa `femiscraper/main.py` con comandos `scrape` (por fuente o `--all`) y `stats`
- Dataclass `ScrapeStats` para reportar guardadas / duplicadas / inválidas por medio

## Capabilities

### New Capabilities

- `scraper-runner`: Orquestación de los 10 scrapers con pipeline clean→normalize→guardar y reporte de ScrapeStats
- `pipeline`: Limpieza de texto (HTML residual, encoding) y normalización de fechas desde formatos divergentes por fuente
- `cli`: Interfaz de línea de comandos para ejecutar scraping por fuente o total, y consultar stats del repositorio

### Modified Capabilities

<!-- ninguna: los contratos de scraping.md y storage.md no cambian -->

## Impact

- **Nuevos archivos**: `femiscraper/scrapers/runner.py`, `femiscraper/pipeline/cleaner.py`, `femiscraper/pipeline/normalizer.py`, `femiscraper/main.py`
- **Sin cambios de schema**: no requiere migración Alembic
- **Dependencias**: usa todos los scrapers ya implementados + `NoticiaRepository` + `Noticia` model existentes
- **Validación**: permite ejecutar los queries F2 contra Postgres para verificar datos capturados
