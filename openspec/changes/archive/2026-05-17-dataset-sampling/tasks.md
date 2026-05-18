## 1. Repository: muestreo por fuente

- [x] 1.1 Agregar `NoticiaRepository.muestrear_fuente(fuente: str, n: int, seed: int) -> list[Noticia]` en `femiscraper/storage/repository.py`
- [x] 1.2 Implementar: consultar IDs por fuente, `random.seed(seed)` + `random.sample` (o todos si count < N), retornar las `Noticia` por esos IDs
- [x] 1.3 Agregar tests al `tests/storage/test_repository.py` usando el fixture `db_session`:
  - `test_muestrear_fuente_exactly_n` (count >= N → exactamente N)
  - `test_muestrear_fuente_less_than_n` (0 < count < N → todos)
  - `test_muestrear_fuente_empty` (count == 0 → lista vacía sin excepción)
  - `test_muestrear_fuente_reproducible` (mismo seed → mismos IDs)

## 2. Estructura del módulo dataset

- [x] 2.1 Crear `femiscraper/dataset/__init__.py` (vacío)
- [x] 2.2 Crear `femiscraper/dataset/sampler.py` con `SampleResult` dataclass y clase `DatasetSampler` (esqueleto)

## 3. Implementación de DatasetSampler

- [x] 3.1 `DatasetSampler.__init__(repository: NoticiaRepository, n: int = 30, seed: int = 42)` — guarda referencias
- [x] 3.2 `DatasetSampler.sample(fuente: str | None = None)`:
  - Si `fuente=None`: itera `_SCRAPER_FACTORIES.keys()` (importado de `femiscraper.main`) y llama `repository.muestrear_fuente()` por cada una
  - Si `fuente` está dado: una sola llamada al repository
  - Acumula warnings cuando el resultado por fuente tiene < N artículos
  - Retorna lista concatenada de `Noticia`
- [x] 3.3 `DatasetSampler.export_csv(noticias, output: Path) -> SampleResult`:
  - Ordena filas por `fuente`, luego `fecha` DESC
  - Escribe CSV con encoding `utf-8-sig`, columnas fijas (`id, fuente, fecha, url, titulo, contenido, etiqueta, notas`)
  - Trunca `contenido` a 1000 chars
  - Deja `etiqueta` y `notas` vacías
  - Retorna `SampleResult(total, por_fuente, warnings)`

## 4. Tests del sampler

- [x] 4.1 Crear `tests/dataset/__init__.py` (vacío)
- [x] 4.2 `tests/dataset/test_sampler.py` usando fixture `db_session` + factory `make_raw_article`:
  - `test_sample_exactly_n`: fuente con 100 artículos → retorna exactamente N
  - `test_sample_less_than_n`: fuente con 10 artículos (N=30) → 10 retornados, warning incluye fuente
  - `test_sample_empty_fuente`: fuente sin artículos → 0 retornados, warning incluye fuente
  - `test_sample_reproducible`: dos llamadas mismo seed → mismo resultado
  - `test_sample_different_seeds`: seeds distintos → resultados distintos
  - `test_sample_fuente_filter`: `fuente="eltribuno"` → solo artículos de eltribuno
  - `test_export_csv_columns`: CSV tiene exactamente 8 columnas en orden correcto
  - `test_export_csv_encoding`: archivo escrito con UTF-8 BOM (tildes y ñ preservados)
  - `test_export_csv_contenido_truncado`: contenido > 1000 chars → truncado a 1000
  - `test_export_csv_orden`: filas agrupadas por fuente, fecha DESC

## 5. Integración CLI

- [x] 5.1 Agregar subparser `sample` en `femiscraper/main.py` con args `--n`, `--output`, `--seed`, `--fuente`
- [x] 5.2 Handler `cmd_sample`:
  - Si `args.fuente` y no está en `_SCRAPER_FACTORIES`: `print` a stderr con fuentes válidas y `sys.exit(1)`
  - Abrir `SessionLocal()`, construir `NoticiaRepository`, construir `DatasetSampler`
  - Llamar `sample()` y `export_csv()`
  - Imprimir resumen con totales por fuente y advertencias `⚠`

## 6. Verificación

- [x] 6.1 `uv run pytest tests/storage/test_repository.py tests/dataset/ -v` — todos pasan
- [x] 6.2 `uv run python -m femiscraper.main sample --help` — muestra ayuda correctamente
- [x] 6.3 `uv run python -m femiscraper.main sample --fuente fuenteInexistente` — sale con código no-cero
- [x] 6.4 `uv run ruff check femiscraper/dataset/ femiscraper/storage/repository.py tests/dataset/` — sin errores de lint
- [x] 6.5 `uv run openspec validate dataset-sampling --strict` — sigue válido
