# Change: Sub-clasificador de `tipo_caso` — capa 2 del esquema de clasificación

## Why

La migración `0004` introdujo el **esquema de dos capas** (F3b §8.3): la capa 1 (`clasificacion`, binaria) decide qué entra al índice RAG, y la capa 2 (`tipo_caso`) preserva la granularidad `femicidio` / `tentativa` / `contexto` que el clasificador binario deliberadamente dejó de aprender. La capa 1 está en producción; **la capa 2 nunca se construyó**.

Hoy la columna existe pero se puebla sólo por import manual del dataset etiquetado:

- **73 de 689** relevantes tienen `tipo_caso` (10,6%). **616 quedan en `NULL`.**
- `NoticiaRepository.femicidios_confirmados()` (`repository.py:207`) filtra por `tipo_caso IN ('femicidio','tentativa')` → devuelve **45 noticias**, todas etiquetadas a mano. Cualquier estadística de femicidios del informe queda limitada a la muestra anotada, no al corpus.
- El gateo de NER/UFEM previsto en F3b §8.5 corre sobre esas mismas 45. El plan de cierre estima "~150 notas con `tipo_caso` de caso" para poblar los campos UFEM: **falta un paso de sub-clasificación que no está especificado en ningún lado**.

Sin la capa 2, el sistema puede decir "esta noticia es del tema" pero no "esta noticia es un femicidio consumado" — que es justamente la pregunta que el TF necesita responder con cobertura de corpus.

## What Changes

- **Dataset de la capa 2**: nuevo `dataset_tipo_caso.csv` exportado desde la DB (fuente de verdad tras el re-etiquetado del 2026-08-16), versionado en el repo. Contiene las 73 noticias con `tipo_caso` asignado: 24 `femicidio` / 21 `tentativa` / 28 `contexto`.
- **Sincronización de `dataset_labels_binario.csv`** (absorbe la tarea pendiente A2): actualizar `etiqueta` a `contexto` en las 27 filas rescatadas que todavía dicen `irrelevante`, para que la columna granular sea coherente con la binaria.
- **Nuevo módulo `femiscraper/classifier/subclassifier.py`**:
  - `SubclassifierTrainer` — mismo pipeline que la capa 1 (TF-IDF 1-2 gramas + `LogisticRegression(class_weight='balanced')`), entrenado sobre las 73 con las 3 clases.
  - `Subclassifier` — predice `tipo_caso` con **abstención**: si la probabilidad máxima no alcanza `UMBRAL_TIPO_CASO`, deja `NULL` en lugar de forzar una etiqueta.
- **Dominio restringido**: el sub-clasificador SÓLO opera sobre `clasificacion = 'relevante'`. Nunca escribe `tipo_caso` en una noticia irrelevante — preserva la invariante `tipo_caso IS NOT NULL ⟹ clasificacion = 'relevante'`.
- **Migración `0005_score_tipo_caso`**: nueva columna `score_tipo_caso` (Float, nullable), análoga a `score_clasificacion`. Permite ordenar la cola de revisión manual y auditar qué asignó el modelo.
- **Nuevo subcomando CLI `subclassify`** con `--model`, `--batch-size`, `--umbral`, `--dry-run`.
- **`femicidios_confirmados()` sin cambios de firma**: pasa a devolver también las sub-clasificadas automáticamente, por efecto de tener más filas pobladas.

## Capabilities

### New Capabilities

- `tipo-caso`: sub-clasificación de noticias relevantes en `femicidio` / `tentativa` / `contexto`, con abstención por confianza y dominio restringido a la capa 1.

### Modified Capabilities

- `cli`: agrega subcomando `subclassify`.
- `storage`: agrega columna `score_tipo_caso` y métodos de consulta de la cola de revisión.

## Impact

- **Nuevo**: `femiscraper/classifier/subclassifier.py`, `tests/classifier/test_subclassifier.py`, `alembic/versions/0005_score_tipo_caso.py`, `dataset_tipo_caso.csv`, `models/subclassifier.joblib` (gitignored, como el de capa 1)
- **Modificado**: `femiscraper/main.py` (subcomando), `femiscraper/storage/models.py` (columna), `femiscraper/storage/repository.py` (cola de revisión), `dataset_labels_binario.csv` (A2)
- **Migración Alembic**: sí — `0005`, aditiva (columna nullable), sin remapeo de datos
- **Dependencias**: ninguna nueva; reutiliza scikit-learn y `calibracion.py`
- **Alcance de datos**: 616 noticias candidatas a sub-clasificación

## Non-Goals

- **NER / extracción UFEM.** Este change habilita el gateo (`tipo_caso IN ('femicidio','tentativa')`) pero no extrae víctima, agresor, vínculo ni modalidad. Eso es F3c.
- **Reemplazar el etiquetado manual.** Con 73 ejemplos el modelo propone, no decide: las de baja confianza quedan en `NULL` para revisión humana.
- **Cambiar la capa 1.** El clasificador binario, su umbral 0.45 y el filtro de indexación de F4 quedan intactos.

## Resultado final (2026-08-25) — capa 2 queda MANUAL

> [!failure] Resultado negativo pre-registrado (design, Decisión 3)
> El piso **precisión ≥ 0.90 por clase con cobertura útil NO se alcanza**:
> precisión `femicidio` 0.683 (calibración anidada, cobertura 49%) / 0.826
> (argmax). Causa raíz: 21–24 ejemplos por clase, por debajo del piso ~40.
> Misma restricción que la capa 1 (F3b). Detalle completo en
> `docs/subclasificador-tipo-caso.md` (limitación registrada para F9).

Entregado del change (bloques 1–6, 33/55 tasks): dataset `dataset_tipo_caso.csv`
versionado, migración `0005_score_tipo_caso`, `SubclassifierTrainer` +
`Subclassifier` (abstención) y evaluación/calibración multiclase con tests.
Capa 2 queda manual: el sub-clasificador se conserva como asistente de
anotación (ordena cola de revisión por `score_tipo_caso`), no en producción.
Bloques 7–10 cancelados (no hay sub-clasificación automática que documentar).
