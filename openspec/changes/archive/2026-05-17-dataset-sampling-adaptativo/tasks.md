## 1. Repository: conteo por fuente

- [x] 1.1 Agregar `NoticiaRepository.contar_por_fuente(fuente: str) -> int` en `femiscraper/storage/repository.py`
- [x] 1.2 Tests en `tests/storage/test_repository.py`:
  - `test_contar_por_fuente_con_articulos`
  - `test_contar_por_fuente_sin_articulos` (retorna 0)

## 2. Refactor de `FuenteStats` y `SampleResult`

- [x] 2.1 En `femiscraper/dataset/sampler.py`, agregar `@dataclass FuenteStats(fuente: str, disponibles: int, muestreados: int, todas: bool)`
- [x] 2.2 Refactor `SampleResult`:
  - `por_fuente: list[FuenteStats]` (era `dict[str, int]`)
  - `fuentes_chicas: list[str]` (reemplaza `warnings`)
  - Eliminar atributo `warnings`
- [x] 2.3 Verificar que ningún otro módulo importa `SampleResult.warnings` (grep)

## 3. `DatasetSampler` con default n=48 y lógica adaptativa

- [x] 3.1 Cambiar default de `__init__` a `n: int = 48`
- [x] 3.2 Refactor `sample(fuente=None) -> list[Noticia]`:
  - Para cada fuente: leer `disponibles = repo.contar_por_fuente(f)`, llamar `repo.muestrear_fuente(f, n, seed)`
  - Construir `FuenteStats(fuente=f, disponibles=disponibles, muestreados=len(batch), todas=(len(batch) < n))`
  - Acumular en `self._stats_pending: list[FuenteStats]`
  - Acumular nombre en `self._fuentes_chicas: list[str]` si `todas=True`
- [x] 3.3 Refactor `export_csv(...) -> SampleResult`:
  - Construir `SampleResult(total=len(noticias), por_fuente=self._stats_pending, fuentes_chicas=self._fuentes_chicas)`
  - Mantener todo lo demás del CSV idéntico (columnas, BOM, truncado, orden por fuente + fecha DESC)
- [x] 3.4 Reset de buffers al inicio de cada `sample(...)` para no acumular entre llamadas

## 4. CLI: default n=48 y nuevo output

- [x] 4.1 En `femiscraper/main.py`, cambiar `p_sample.add_argument("--n", ...)` con `default=48`
- [x] 4.2 Refactor `cmd_sample` para iterar `result.por_fuente` (no `por_fuente.items()`):
  - Línea por fuente: `f"    {stats.fuente:<20} {stats.muestreados}"` + sufijo `"(todas las disponibles)"` si `stats.todas`
  - Si `result.fuentes_chicas`: imprimir línea final `f"  Fuentes chicas (< {args.n} disponibles): " + ", ".join(result.fuentes_chicas)`
- [x] 4.3 Eliminar referencias al símbolo `⚠` y al término `warnings` en el output

## 5. Tests del sampler

- [x] 5.1 Actualizar `tests/dataset/test_sampler.py` para el nuevo default y forma de `SampleResult`:
  - Tests que usaban `n=30` ajustan a `n=48` o pasan `n=30` explícito si validan el comportamiento N≠default
  - Tests que verificaban `result.warnings` ahora verifican `result.fuentes_chicas` y `FuenteStats.todas`
- [x] 5.2 `test_sample_default_n_es_48`: `DatasetSampler(repo)` → invoca `muestrear_fuente` con `n=48`
- [x] 5.3 `test_sample_fuente_chica_sin_warning`: fuente con 13 artículos y `n=48` → `FuenteStats(disponibles=13, muestreados=13, todas=True)` y la fuente está en `fuentes_chicas`
- [x] 5.4 `test_sample_fuente_vacia`: fuente con 0 artículos → `FuenteStats(disponibles=0, muestreados=0, todas=True)` en `fuentes_chicas`
- [x] 5.5 `test_sample_total_corpus_actual` (smoke): poblar fixture con `todojujuy=595, somosjujuy=337, jujuyaldia=193, pregon=167, eltribuno=77, jujuyalmomento=64, quepasajujuy=63, elsubmarino=32, portaldelnorte=17, jujuynoticias=13`, ejecutar `sample(n=48)`, asserts: `390 <= total <= 410` y `set(fuentes_chicas) == {"elsubmarino", "portaldelnorte", "jujuynoticias"}`

## 6. Verificación

- [x] 6.1 `uv run pytest tests/dataset/ tests/storage/test_repository.py -v` — todo pasa
- [x] 6.2 `uv run python -m femiscraper.main sample --help` — muestra `--n` con default `48`
- [x] 6.3 `uv run python -m femiscraper.main sample --output /tmp/check.csv` — genera ~398 filas, imprime el resumen con `"(todas las disponibles)"` y la línea de fuentes chicas
- [x] 6.4 `uv run ruff check femiscraper/dataset/ femiscraper/storage/repository.py femiscraper/main.py tests/dataset/ tests/storage/test_repository.py` — sin errores
- [x] 6.5 `uv run openspec validate dataset-sampling-adaptativo --strict` — sigue válido
