## Why

El etiquetado manual de F3 está completo (398/398 artículos). Ahora hay que cerrar el ciclo: entrenar un clasificador sobre ese dataset y aplicarlo a las 1558 noticias en la BD, poblando la columna `clasificacion` que hasta ahora está en `sin_clasificar`.

Sin este change, F4 sigue embebiendo con `--include-unclassified` (cobertura total pero sin filtro de relevancia), y F5/F6 no pueden distinguir automáticamente femicidios de noticias policiales irrelevantes.

El clasificador elegido es **TF-IDF + Logistic Regression con `class_weight='balanced'`**. La distribución real del corpus (89% irrelevante, 5.8% femicidio, 4.8% tentativa) refleja la proporción de casos en los medios digitales jujueños — no es un artefacto del muestreo. BERT fue descartado porque con 42 ejemplos positivos totales (23 femicidio + 19 tentativa) el riesgo de overfitting supera el beneficio frente al clasificador lineal.

## What Changes

- Nuevo módulo `femiscraper/classifier/`:
  - `trainer.py` — `ClassifierTrainer`: carga `dataset_labels.csv`, prepara features (TF-IDF sobre `titulo + " " + contenido`), entrena LR con `class_weight='balanced'`, evalúa con cross-validation estratificada, exporta el modelo.
  - `predictor.py` — `Predictor`: carga el modelo `.joblib` y expone `predict(textos) -> list[tuple[str, float]]` (clase + score de probabilidad).
  - `__init__.py`
- Nuevo directorio `models/` en la raíz del repo (ignorado por git excepto el `.gitkeep`) para persistir los artefactos entrenados.
- Nuevo subcomando `train` en el CLI:
  - Lee `dataset_labels.csv`, entrena, imprime métricas de CV, guarda el modelo en `models/classifier.joblib`.
- Nuevo subcomando `classify` en el CLI:
  - Carga el modelo desde `models/classifier.joblib`, itera `repo.sin_clasificar()`, predice en batches, persiste con `repo.actualizar_clasificacion(id, clase, score)`.
  - Args: `--batch-size` (default 256), `--dry-run` (muestra conteo sin persistir).
- Dependencias nuevas: `scikit-learn` en el grupo principal de `pyproject.toml`. `joblib` ya viene incluido con scikit-learn.
- Tests en `tests/classifier/`.

## Capabilities

### New Capabilities

- `classifier`: contrato del módulo `femiscraper/classifier/` — `ClassifierTrainer`, `Predictor`, manejo de desbalanceo, persistencia del modelo.

### Modified Capabilities

- `cli`: nuevos subcomandos `train` y `classify`.

## Impact

- **Código nuevo:**
  - `femiscraper/classifier/__init__.py`
  - `femiscraper/classifier/trainer.py`
  - `femiscraper/classifier/predictor.py`
  - `models/.gitkeep`
  - `tests/classifier/__init__.py`
  - `tests/classifier/test_trainer.py`
  - `tests/classifier/test_predictor.py`
  - `tests/test_cli_train.py`
  - `tests/test_cli_classify.py`
- **Código modificado:**
  - `femiscraper/main.py` — nuevos subparsers `train` y `classify`.
  - `pyproject.toml` — agregar `scikit-learn`.
  - `.gitignore` — ignorar `models/*.joblib` (artefactos binarios).
- **Sin cambios de schema** — `clasificacion` y `score_clasificacion` ya están en la BD desde `add-pgvector-schema`.
- **Dependencias previas:** `add-pgvector-schema` aplicado (columna `clasificacion` + `repo.sin_clasificar()` + `repo.actualizar_clasificacion()`).
