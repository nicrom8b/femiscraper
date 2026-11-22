# Tasks — add-tipo-caso-classifier

## 1. Datasets de la capa 2

- [x] 1.1 Exportar desde la DB las noticias con `tipo_caso IS NOT NULL` a `dataset_tipo_caso.csv` (columnas: `id`, `fuente`, `fecha`, `url`, `titulo`, `contenido`, `tipo_caso`, `notas`)
- [x] 1.2 Verificar la distribución exportada: 24 `femicidio` / 21 `tentativa` / 28 `contexto` = 73 filas
- [x] 1.3 Verificar que las 3 VG de Palpalá (ids 225, 2426, 2044) estén incluidas — no venían del CSV de capa 1
- [x] 1.4 **A2**: actualizar `etiqueta` a `contexto` en las 27 filas de `dataset_labels_binario.csv` que dicen `irrelevante` con `Clasificador Binario = relevante`
- [x] 1.5 Verificar coherencia final del CSV binario: `etiqueta != 'irrelevante'` ⟺ `Clasificador Binario == 'relevante'`, sin excepciones
- [x] 1.6 Commitear ambos CSV (son artefactos citables en F9)

## 2. Migración 0005 — score_tipo_caso

- [x] 2.1 Test en `tests/storage/`: `Noticia` acepta `score_tipo_caso` nullable con default `None`
- [x] 2.2 Correr — debe fallar
- [x] 2.3 Agregar la columna a `femiscraper/storage/models.py`
- [x] 2.4 Generar la migración con `alembic revision --autogenerate -m "score_tipo_caso"` y revisar el archivo generado
- [x] 2.5 Aplicar `alembic upgrade head`, verificar `alembic check` en sync, y probar `downgrade -1` + `upgrade head`
- [x] 2.6 Verificar que las 73 filas manuales quedaron con `score_tipo_caso = NULL`
- [x] 2.7 Correr — verdes

## 3. SubclassifierTrainer

- [x] 3.1 Tests en `tests/classifier/test_subclassifier.py` con CSV sintético de 3 clases: carga el dataset, construye el pipeline, entrena y persiste el artefacto
- [x] 3.2 Test: dataset sin ejemplos de una de las 3 clases → error que nombra la clase ausente
- [x] 3.3 Test: dataset con una clase fuera del enum → error explícito
- [x] 3.4 Correr — fallan por módulo inexistente
- [x] 3.5 Implementar `SubclassifierTrainer` en `femiscraper/classifier/subclassifier.py` (TF-IDF 1-2 gramas + LogReg balanced, mismo pipeline que capa 1)
- [x] 3.6 Correr — verdes

## 4. Subclassifier con abstención

- [x] 4.1 Tests: probabilidad máxima ≥ umbral → asigna clase y score; probabilidad máxima < umbral → `None` con score; `umbral=0.0` → argmax puro
- [x] 4.2 Correr — fallan
- [x] 4.3 Implementar `Subclassifier.predict()` devolviendo `tuple[str | None, float]`
- [x] 4.4 Correr — verdes
- [x] 4.5 `ruff check` — sin errores

## 5. Evaluación y calibración del umbral

- [x] 5.1 Tests de las métricas: cobertura, precisión por clase sobre no-abstenidas, matriz de confusión 3×3, F1 macro con dispersión entre folds
- [x] 5.2 Correr — fallan
- [x] 5.3 Implementar la evaluación reutilizando la maquinaria de `femiscraper/classifier/calibracion.py`, adaptada a multiclase
- [x] 5.4 Implementar la calibración del umbral en fold interno (piso de precisión ≥ 0.90 por clase, maximizando cobertura), medida en fold externo
- [x] 5.5 Correr — verdes

## 6. Entrenar y evaluar sobre datos reales

- [x] 6.1 Entrenar sobre `dataset_tipo_caso.csv` y generar `docs/subclasificador-tipo-caso.md` con las métricas
- [x] 6.2 Registrar la matriz de confusión, con foco en la confusión `femicidio` ↔ `tentativa`
- [x] 6.3 **Punto de decisión:** si no se alcanza precisión ≥ 0.90 por clase con cobertura útil, documentar el resultado negativo y detener el change acá — la capa 2 queda manual y se registra la limitación para F9 (ver design, Decisión 3) — **DECIDIDO 2026-08-25: la capa 2 queda manual.** El piso 0.90 no se alcanza: precisión `femicidio` 0.683 (calibración anidada, cobertura 49%) / 0.826 argmax. Ver `docs/subclasificador-tipo-caso.md`. El sub-clasificador se conserva como asistente de anotación (ordena la cola de revisión vía `score_tipo_caso`), no se ejecuta en producción.
- [x] 6.4 Fijar `UMBRAL_TIPO_CASO` con el valor calibrado y documentar la elección — **NO aplica:** al detener la capa 2 manual (6.3), no se fija umbral de producción. `UMBRAL_TIPO_CASO = 0.90` en `subclassifier.py` queda como piso de la herramienta de asistencia a la anotación, no como umbral de corrida.

## 7. Batch + repository — **CANCELADO 2026-08-25 (decisión 6.3, capa 2 manual)**

> No aplican: al detener la capa 2 automática no hay corrida batch de producción
> ni cola de candidatos que alimentar. La cola de revisión manual vía
> `score_tipo_caso` queda como mejora futura (asistencia de anotación, ya
> registrada en `docs/subclasificador-tipo-caso.md`).

- [x] 7.1 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Tests del repository: cola de candidatos (`relevante AND tipo_caso IS NULL`), cola de revisión (`tipo_caso IS NULL AND score_tipo_caso IS NOT NULL` ordenada desc)
- [x] 7.2 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Test: las noticias con `tipo_caso` ya asignado nunca se sobrescriben
- [x] 7.3 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Test: ninguna noticia `irrelevante` recibe `tipo_caso`
- [x] 7.4 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Correr — fallan
- [x] 7.5 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Implementar los métodos en `femiscraper/storage/repository.py` y `subclassify_pending()` en el módulo batch
- [x] 7.6 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Correr — verdes

## 8. CLI — **CANCELADO 2026-08-25 (decisión 6.3, capa 2 manual)**

> No aplican: la sub-clasificación no se ejecuta en producción, por lo que no
> se implementa el subcomando `subclassify` ni el flag de esquema en `train`
> de la capa 2.

- [x] 8.1 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Tests en `tests/test_cli_*`: `subclassify --help` lista los flags; `--dry-run` no escribe; modelo ausente → exit 1 con mensaje accionable; resumen incluye abstenciones
- [x] 8.2 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Test: `train` sin flag de capa 2 mantiene el comportamiento binario actual
- [x] 8.3 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Correr — fallan
- [x] 8.4 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Implementar el subcomando `subclassify` y el flag de esquema en `train`
- [x] 8.5 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Correr — verdes

## 9. Corrida de producción — **CANCELADO 2026-08-25 (decisión 6.3, capa 2 manual)**

- [x] 9.1 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. `subclassify --dry-run` sobre las 616 candidatas y revisar la distribución propuesta
- [x] 9.2 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Revisar a mano una muestra de ~20 asignaciones antes de escribir
- [x] 9.3 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Correr `subclassify` y registrar cobertura obtenida y abstenciones
- [x] 9.4 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Verificar la invariante: `SELECT count(*) FROM noticias WHERE tipo_caso IS NOT NULL AND clasificacion <> 'relevante'` = 0
- [x] 9.5 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Verificar que las 73 manuales siguen intactas
- [x] 9.6 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Registrar el nuevo total de `femicidios_confirmados()` para D1

## 10. Documentación y cierre — **PARCIALMENTE CANCELADO (decisión 6.3)**

> 10.1/10.2 cancelados (no hay comandos de capa 2 a documentar). 10.3
> (vault: F3b resultado negativo) es parte del cierre y se ejecuta. 10.4
> (suite + ruff + alembic check) corre sobre lo implementado. 10.5 cancelado
> (no hay subcomando que validar en la imagen serve).

- [x] 10.4 Suite completa verde + `ruff check` + `alembic check` (sobre lo implementado: migración 0005 + módulos de capa 2)
- [x] 10.1 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Actualizar `CLAUDE.md`: comandos de entrenamiento y sub-clasificación de la capa 2
- [x] 10.2 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. Actualizar `ARCHITECTURE.md` con el esquema de dos capas completo
- [x] 10.3 Actualizar el vault: F3b (resultados de la capa 2, resultado negativo) — **completado 2026-08-25** en `mordor-vault`, F3b §10.4
- [x] 10.5 Descartado: el sub-clasificador ML dio resultado negativo (`docs/subclasificador-tipo-caso.md`) y lo reemplazó `add-tipo-caso-llm`. `docker compose build` y validación del subcomando en la imagen `serve`
