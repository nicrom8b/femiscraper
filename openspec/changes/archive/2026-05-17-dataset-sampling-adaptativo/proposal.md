## Why

El change `dataset-sampling` (archivado 2026-05-17) implementó un sampler funcional, pero el spec maestro de F3 (`dataset-sampling.md`, versión 2026-05-17) actualizó dos aspectos clave que el código actual no refleja:

1. **Default `--n=48`**, no 30. Con el corpus actual (1.558 artículos) `n=48` produce ~398 artículos, suficientes para fine-tuning de BERT con ~40 ejemplos de la clase minoritaria (`tentativa`); `n=30` queda corto (~27 ejemplos).
2. **Fuentes chicas son INFO, no WARNING.** Tomar todas las noticias de una fuente cuando tiene menos de N es comportamiento esperado y deseado (las fuentes chicas pueden tener noticias críticas que no se pueden permitir descartar). El log y el `SampleResult` deben distinguir "cantidad disponible insuficiente" de "anomalía a revisar".

Sin este realineamiento, la ejecución default del CLI produce un dataset demasiado chico y el output sugiere falsamente que las fuentes con `<N` artículos son un problema.

## What Changes

- **BREAKING** `SampleResult` cambia su forma:
  - `por_fuente` pasa de `dict[str, int]` a `list[FuenteStats]` con campos `fuente, disponibles, muestreados, todas`.
  - Se reemplaza `warnings: list[str]` por `fuentes_chicas: list[str]` (semántica de info, no de advertencia).
- **BREAKING** Default `--n` y `DatasetSampler(n=)` pasan de **30 a 48**.
- Output del CLI:
  - Filas con `count < n_solicitado` se imprimen con el sufijo `"(todas las disponibles)"` en lugar del símbolo `⚠`.
  - Al final del resumen, una línea adicional lista las fuentes chicas: `"Fuentes chicas (< 48 disponibles): elsubmarino, portaldelnorte, jujuynoticias"`.
- Test nuevo `test_sample_total_corpus_actual`: smoke test sobre un fixture con el conteo real del corpus (1558 artículos en 10 fuentes) → con N=48 el resultado debe estar entre 390 y 410.
- Test renombrado/ajustado: `test_sample_exactly_n` y derivados pasan a usar `N=48` para reflejar el nuevo default.

## Capabilities

### New Capabilities

(ninguna)

### Modified Capabilities

- `dataset-sampling`: refactor del `SampleResult`, semántica de fuentes chicas, nuevo default `n=48`.
- `cli`: nuevo default `--n=48`, output ajustado del subcomando `sample`.

## Impact

- **Código modificado:**
  - `femiscraper/dataset/sampler.py` — nuevo dataclass `FuenteStats`, `SampleResult` refactorizado, default `n=48`, `_pending_warnings` → `_pending_fuentes_chicas`.
  - `femiscraper/main.py` — default `--n` pasa a 48, `cmd_sample` actualiza el output al formato del spec maestro.
  - `tests/dataset/test_sampler.py` — ajuste de fixtures a `N=48`, nuevos tests, eliminación de los tests basados en `warnings`.
- **Sin cambios** en `NoticiaRepository.muestrear_fuente()`.
- **Sin cambios de schema.**
- **Consumidores externos:** ninguno por ahora (el sampler aún no se importa desde notebooks de F3). Si hubiera, deberían adaptarse a la nueva forma de `SampleResult`.
- **Dependencias:** solo stdlib.
