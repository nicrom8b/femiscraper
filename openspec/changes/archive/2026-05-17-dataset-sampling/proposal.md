## Why

El proyecto acumula artículos en la tabla `noticias` pero no tiene forma de producir el dataset etiquetado que necesita el clasificador de femicidios (F3). Sin un mecanismo de muestreo estratificado, el anotador tendría que exportar y filtrar los datos manualmente cada vez que se necesite ampliar el conjunto de entrenamiento.

## What Changes

- Nuevo método `NoticiaRepository.muestrear_fuente(fuente, n, seed)` para que el acceso a datos siga la regla del proyecto (todo lectura/escritura va por el repository, ver `openspec/specs/storage.md`)
- Nuevo módulo `femiscraper/dataset/sampler.py` con `DatasetSampler` y `SampleResult`, que delega el muestreo en el repository
- Nuevo subcomando `sample` en el CLI (`femiscraper/main.py`) con validación de `--fuente` contra `_SCRAPER_FACTORIES`
- Exportación a CSV con encoding UTF-8 BOM, columnas predefinidas y columnas vacías para anotación (`etiqueta`, `notas`)
- Tests unitarios en `tests/dataset/test_sampler.py` y tests del nuevo método en `tests/storage/test_repository.py`

## Capabilities

### New Capabilities

- `dataset-sampling`: Muestreo estratificado por fuente de la tabla `noticias` y exportación a CSV listo para etiquetado manual en Google Sheets / Excel.

### Modified Capabilities

- `cli`: Se agrega el subcomando `sample` al CLI existente (`main.py`).

## Impact

- **Código nuevo:** `femiscraper/dataset/__init__.py`, `femiscraper/dataset/sampler.py`, `tests/dataset/test_sampler.py`
- **Código modificado:**
  - `femiscraper/storage/repository.py` — agrega `muestrear_fuente()` (no rompe la API existente)
  - `femiscraper/main.py` — nuevo subparser `sample`
  - `tests/storage/test_repository.py` — tests del nuevo método
- **Dependencias:** solo stdlib (`csv`, `random`, `pathlib`) + SQLAlchemy (ya en el proyecto)
- **Sin cambios de schema** — solo lectura de la tabla `noticias` existente
