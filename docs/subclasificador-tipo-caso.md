# Subclasificador de `tipo_caso` (capa 2) — resultado negativo documentado

**Fecha:** 2026-08-25
**Change:** `add-tipo-caso-classifier` — detenido en el punto de decisión (task 6.3)
**Dataset:** `dataset_tipo_caso.csv` (73 noticias: 24 `femicidio` / 21 `tentativa` / 28 `contexto`)
**Pipeline:** TF-IDF 1-2 gramas + `LogisticRegression(class_weight='balanced')` (igual que capa 1)

---

## Criterio pre-registrado (design, Decisión 3)

> Umbral de abstención que **maximiza cobertura sujeta a un piso de precisión ≥ 0.90 por clase** sobre las predicciones no-abstenidas. Si la precisión de `femicidio` no llega a 0.90 con cobertura razonable, la conclusión defendible es *"la capa 2 automática no es viable con este volumen de anotación"* — un resultado negativo válido para el informe, no un fracaso.

## Método

- **Evaluación:** CV estratificada 5-fold (seed 42), probabilidades out-of-fold con `cross_val_predict`.
- **Calibración honesta:** umbral elegido en fold **interno** (maximizando cobertura con piso de precisión 0.90 por clase sobre no-abstenidas), medido en el fold **externo** intacto (`calibracion_anidada` adaptada a multiclase).
- Herramienta: `femiscraper/classifier/evaluacion_tipo_caso.py`.

## Resultados

### 1. Sin abstención (argmax, umbral 0.0)

| Clase | Precisión |
|---|---:|
| `femicidio` | 0.826 |
| `tentativa` | 0.857 |
| `contexto` | 0.759 |
| **F1 macro** | **0.813** (disp. entre folds: 0.065) |

Matriz de confusión (filas = real, columnas = predicho; orden: contexto, femicidio, tentativa):

| | contexto | femicidio | tentativa |
|---|---|---|---|
| **contexto** | 22 | 4 | 2 |
| **femicidio** | 4 | 19 | 1 |
| **tentativa** | 3 | 0 | 18 |

**Confusión crítica `femicidio ↔ tentativa`:** 4 femicidios clasificados como tentativa + 4 tentativas como femicidio — la confusión exacta que la Decisión 2 señala que corrompe el conteo.

### 2. Barrido de umbral (out-of-fold)

| Umbral | Cobertura | Prec `femicidio` | Prec `tentativa` | Prec `contexto` |
|---:|---:|---:|---:|---:|
| 0.00 | 1.000 | 0.826 | 0.857 | 0.759 |
| 0.40 | 0.493 | 0.833 | 1.000 | 0.909 |
| 0.45 | 0.315 | 0.818 | 1.000 | 0.667 |
| 0.50 | 0.123 | 1.000 | 1.000 | 0.000 |

### 3. Calibración anidada (piso 0.90, fold externo intacto)

| Métrica | Valor |
|---|---:|
| Umbral elegido (5 folds) | 0.40 en todos |
| **Cobertura reportada** | **0.492** (disp. 0.118) |
| Precisión `femicidio` (fold externo) | **0.683** |
| Precisión `tentativa` | 1.000 |
| Precisión `contexto` | 0.900 |

## Conclusión (resultado negativo pre-registrado)

El piso **precisión ≥ 0.90 por clase con cobertura útil NO se alcanza**. La clase bloqueante es `femicidio` (0.683 en fold externo a cobertura 49%; en argmax total queda en 0.826 < 0.90). Subir el umbral no ayuda: a 0.50 la cobertura cae a 12% y `contexto` colapsa a precisión 0.

**Causa raíz: escasez de datos** — 21–24 ejemplos por clase, por debajo del piso de ~40 que justificó el sample de F3. Es la misma restricción de la F3b (F1 macro 0.653), ahora en versión 3-clases sin la "salida binaria" que la resolvió en la capa 1.

**Decisión (task 6.3):** la **capa 2 queda manual**. El sub-clasificador se mantiene en el repo como herramienta de asistencia a la anotación (el `score_tipo_caso` permite ordenar la cola de revisión por confianza), pero **no** se ejecuta en producción para poblar `tipo_caso` automáticamente.

**Implicancias para el informe (F9), capítulo limitaciones:**
1. La cobertura de `tipo_caso` (y por ende de `femicidios_confirmados()`) queda limitada a las **73 anotaciones manuales** — no crece con el corpus.
2. Es un resultado **consistente con la tesis de escasez de datos** ya documentada en F3b §4 y con Gómez 2023 (subregistro). Refuerza la decisión metodológica del proyecto de priorizar anotación humana con la capa 2 como propuesta-no-decision.
3. Recomendación futura (anotada en el design, alternativas): embeddings como features (e5 ya integrado) o ampliar el etiquetado de capa 2 a ~40+/clase, dependiente de tarea B4.

## Artefactos

| Pieza | Ruta |
|---|---|
| Módulo entrenador + abstención | `femiscraper/classifier/subclassifier.py` |
| Evaluación/calibración multiclase | `femiscraper/classifier/evaluacion_tipo_caso.py` |
| Tests (15, verdes) | `tests/classifier/test_subclassifier.py`, `tests/classifier/test_evaluacion_tipo_caso.py` |
| Migración `score_tipo_caso` | `alembic/versions/0005_score_tipo_caso.py` |
| Dataset versionado | `dataset_tipo_caso.csv` |