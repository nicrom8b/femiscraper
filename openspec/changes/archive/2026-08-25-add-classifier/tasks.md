## 1. Dependencias

- [x] 1.1 Agregar `scikit-learn>=1.6` a las dependencias principales en `pyproject.toml`.
- [x] 1.2 Correr `uv sync` y verificar que `sklearn` importa sin error.
- [x] 1.3 Agregar `models/*.joblib` a `.gitignore`.
- [x] 1.4 Crear `models/.gitkeep` para que el directorio exista en el repo.

## 2. Módulo classifier/trainer.py

- [x] 2.1 Crear `femiscraper/classifier/__init__.py` vacío.
- [x] 2.2 Crear `femiscraper/classifier/trainer.py` con clase `ClassifierTrainer`:
  - `__init__(self, csv_path: str | Path)` — recibe la ruta al `dataset_labels.csv`.
  - `load_dataset() -> tuple[list[str], list[str]]` — lee el CSV, concatena `titulo + " " + contenido` como features `X`, devuelve `(X, y)`.
  - `build_pipeline() -> Pipeline` — retorna `Pipeline([("tfidf", TfidfVectorizer(ngram_range=(1,2), max_features=50_000, sublinear_tf=True)), ("clf", LogisticRegression(class_weight="balanced", max_iter=1000, C=1.0))])`.
  - `evaluate(pipeline, X, y, cv=5) -> dict` — `StratifiedKFold(n_splits=cv)`, calcula `f1_macro`, `precision_macro`, `recall_macro` promedio sobre los folds. Retorna dict con las métricas y scores por fold.
  - `train(output_path: str | Path) -> dict` — llama `load_dataset()`, `build_pipeline()`, `evaluate()`, entrena el pipeline final sobre todo el dataset, guarda con `joblib.dump(pipeline, output_path)`, retorna las métricas de CV.

## 3. Módulo classifier/predictor.py

- [x] 3.1 Crear `femiscraper/classifier/predictor.py` con clase `Predictor`:
  - `__init__(self, model_path: str | Path)` — carga el pipeline con `joblib.load(model_path)`. Levanta `FileNotFoundError` con mensaje claro si el archivo no existe (orientar a correr `femiscraper train`).
  - `predict(textos: list[str]) -> list[tuple[str, float]]` — retorna lista de `(clase, score)` donde `score` es `predict_proba(texto)[clase_predicha]`. Para lista vacía retorna lista vacía sin invocar el modelo.

## 4. Tests del trainer

- [x] 4.1 Crear `tests/classifier/__init__.py`.
- [x] 4.2 Crear `tests/classifier/test_trainer.py`:
  - `test_load_dataset_retorna_398_filas` — usa el `dataset_labels.csv` real del repo.
  - `test_load_dataset_clases_correctas` — solo `femicidio`, `tentativa`, `irrelevante`.
  - `test_build_pipeline_tiene_tfidf_y_lr` — verifica steps del pipeline.
  - `test_evaluate_retorna_metricas_esperadas` — con dataset real, f1_macro en el dict.
  - `test_train_guarda_archivo_joblib` — `tmp_path / "clf.joblib"` existe después de `train()`.
  - `test_train_metricas_f1_mayor_cero` — f1_macro > 0 (smoke test mínimo).

## 5. Tests del predictor

- [x] 5.1 Crear `tests/classifier/test_predictor.py`:
  - `test_predict_retorna_clase_valida` — carga modelo real (entrenado en tmp_path), predice un texto, la clase está en `{"femicidio", "tentativa", "irrelevante"}`.
  - `test_predict_score_entre_0_y_1` — score está en [0, 1].
  - `test_predict_lista_vacia_retorna_lista_vacia`.
  - `test_predictor_modelo_no_existe_lanza_error` — `FileNotFoundError` con mensaje que menciona `femiscraper train`.
  - `test_predict_batch_misma_longitud` — `predict(n textos)` retorna n resultados.

## 6. CLI: subcomando train

- [x] 6.1 En `femiscraper/main.py`, agregar:
  - Subparser `train` con args:
    - `--csv` (default: `dataset_labels.csv` relativo al cwd).
    - `--output` (default: `models/classifier.joblib`).
    - `--cv` (int, default: 5, número de folds).
  - Handler `cmd_train`:
    - Construir `ClassifierTrainer(args.csv)`.
    - Llamar `trainer.train(args.output)`.
    - Imprimir métricas de CV: F1 macro, precisión macro, recall macro (por fold y promedio).
    - Si F1 macro < 0.80: imprimir warning `[WARN] F1 macro {valor:.3f} < 0.80 — criterio del TF no alcanzado`.
    - Imprimir ruta del modelo guardado.

## 7. CLI: subcomando classify

- [x] 7.1 En `femiscraper/main.py`, agregar:
  - Subparser `classify` con args:
    - `--model` (default: `models/classifier.joblib`).
    - `--batch-size` (int, default: 256).
    - `--dry-run` (action store_true).
  - Handler `cmd_classify`:
    - Cargar `Predictor(args.model)` — si falla con `FileNotFoundError`: stderr + `sys.exit(1)`.
    - Si `--dry-run`: contar `repo.sin_clasificar()`, imprimir conteo, return.
    - Iterar `repo.sin_clasificar()` en batches de `args.batch_size`.
    - Para cada batch: `predictor.predict([n.titulo + " " + n.contenido for n in batch])`.
    - Para cada `(noticia, (clase, score))`: `repo.actualizar_clasificacion(noticia.id, clase, score)`.
    - Imprimir resumen al final: total clasificadas por clase.

## 8. Tests del CLI

- [x] 8.1 Crear `tests/test_cli_train.py`:
  - `test_train_guarda_modelo_y_imprime_metricas` — mock de `ClassifierTrainer.train`, verifica que se imprime F1.
  - `test_train_csv_no_existe_sale_no_cero`.
  - `test_train_warning_si_f1_bajo` — mock train retorna f1_macro=0.5, verifica línea WARN en stdout.
- [x] 8.2 Crear `tests/test_cli_classify.py`:
  - `test_classify_dry_run_no_persiste` — mock de `repo.sin_clasificar()`, verifica que `actualizar_clasificacion` no se llama.
  - `test_classify_modelo_no_existe_sale_no_cero`.
  - `test_classify_persiste_clase_y_score` — mock de `Predictor.predict`, verifica llamadas a `actualizar_clasificacion`.
  - `test_classify_batch_size_respetado`.

## 9. Verificación

- [x] 9.1 `uv run pytest tests/classifier/ -v` — todos los tests pasan.
- [x] 9.2 `uv run pytest tests/test_cli_train.py tests/test_cli_classify.py -v` — todos pasan.
- [x] 9.3 `uv run python -m femiscraper train` — Imprime métricas de CV, guarda `models/classifier.joblib`. Verificado: `models/classifier.joblib` presente (1.9 MB).
- [x] 9.4 Verificar F1 macro ≥ 0.80. Si no: registrar resultado en la nota de F3 y evaluar con directora. — Resuelto: reformulación a clasificador binario (ver `docs/protocolo-etiquetado-binario.md` y `docs/calibracion-umbral.md`), F1(relevante) alcanzado con umbral 0.45.
- [x] 9.5 `uv run python -m femiscraper classify --dry-run` — imprime conteo de `sin_clasificar`.
- [x] 9.6 `uv run python -m femiscraper classify` — clasifica las 1558 noticias. Verificado: 0 `sin_clasificar`.
- [x] 9.7 Verificar en psql: — `relevante` 689 / `irrelevante` 2535.
  ```sql
  SELECT clasificacion, count(*) FROM noticias GROUP BY clasificacion ORDER BY count DESC;
  ```
- [x] 9.8 `uv run ruff check femiscraper/classifier/ femiscraper/main.py tests/classifier/ tests/test_cli_train.py tests/test_cli_classify.py` — sin errores.
- [x] 9.9 `uv run pytest` — suite completa verde (excepto los 3 `@pytest.mark.slow` ya conocidos).
