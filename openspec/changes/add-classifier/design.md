## Context

Este change cierra F3b (entrenamiento del clasificador). El dataset etiquetado (398 artículos, completado 2026-06-07) es la entrada; la columna `clasificacion` poblada en las 1558 noticias es la salida.

La distribución del dataset — `irrelevante: 356 (89.4%)`, `femicidio: 23 (5.8%)`, `tentativa: 19 (4.8%)` — refleja la realidad del corpus: la sección policiales de los diarios digitales jujueños cubre robos, accidentes y otros delitos que superan ampliamente a los femicidios. El desbalanceo no es un problema del muestreo; es una característica del dominio que el clasificador debe manejar explícitamente.

## Goals / Non-Goals

**Goals:**
- Clasificador reproducible: mismo dataset + mismo comando → mismo modelo.
- Métrica objetivo: F1 macro ≥ 0.80 en cross-validation estratificada 5-fold.
- Pipeline simple: TF-IDF sobre título + contenido → Logistic Regression. Sin dependencias externas pesadas.
- CLI usable: `train` para entrenar y evaluar, `classify` para aplicar a la BD.
- Idempotencia de `classify`: re-correr sobre noticias ya clasificadas es seguro (el repo filtra solo `sin_clasificar`).

**Non-Goals:**
- Fine-tuning de BERT / modelos transformer — descartado por tamaño del dataset (42 ejemplos positivos).
- Clasificación incremental online — el clasificador se re-entrena completo cuando hay nuevos datos etiquetados.
- NER (extracción de entidades) — es F3c, change separado.
- Reentrenamiento automático — manual, por decisión del operador.

## Decisions

### TF-IDF + Logistic Regression con class_weight='balanced'

**Decisión:** Pipeline `TfidfVectorizer(ngram_range=(1,2), max_features=50_000, sublinear_tf=True)` + `LogisticRegression(class_weight='balanced', max_iter=1000, C=1.0)`. Evaluado con `StratifiedKFold(n_splits=5)`.

**Alternativas consideradas:**
- **BERT fine-tuning (BETO / RoBERTa-base-bne):** descartado — con 19 ejemplos de `tentativa` (la clase más escasa) el riesgo de overfitting es alto y la evaluación con CV sería inestable. El piso estimado era ~40 para `tentativa`, y solo tenemos 19.
- **SVM con kernel RBF:** descartado — LR con `class_weight='balanced'` es equivalente en calidad para este problema y más fácil de interpretar (probabilidades calibradas directas).
- **Zero-shot LLM:** descartado — no reproducible formalmente para el TF.

**Rationale:** TF-IDF captura bien el vocabulario específico del dominio (femicidio, tentativa, víctima, imputado, etc.). El parámetro `class_weight='balanced'` compensa el desbalanceo 89/11 de forma automática y auditada. `sublinear_tf=True` reduce el peso de términos muy frecuentes (nombres de medios, frases de boilerplate).

### Feature: título + contenido concatenados

**Decisión:** `texto = noticia.titulo + " " + noticia.contenido`. Sin preprocesamiento adicional (sin stemming, sin stopwords explícitas).

**Rationale:** El título concentra las palabras clave del hecho; el contenido da contexto. TF-IDF con IDF ya penaliza los términos muy frecuentes entre documentos (equivale a stopwords estadísticas). El `clean_text()` del pipeline ya limpió el HTML en el momento del scraping; el contenido en BD ya está limpio.

### Persistencia del modelo: joblib en `models/`

**Decisión:** El modelo se guarda como `models/classifier.joblib`. El directorio `models/` tiene un `.gitkeep` pero los `.joblib` están en `.gitignore`. Para reproducir el modelo: `uv run python -m femiscraper train`.

**Alternativa considerada:** ONNX para portabilidad.

**Rationale:** El modelo solo se usa dentro del mismo proceso Python. ONNX añade complejidad sin beneficio real para este prototipo. `joblib` es el estándar de scikit-learn, eficiente para modelos sparse (TF-IDF produce matrices sparse).

### `classify` solo procesa `sin_clasificar`

**Decisión:** `cmd_classify` llama `repo.sin_clasificar()` que filtra `WHERE clasificacion = 'sin_clasificar'`. Re-clasificar noticias ya clasificadas requiere un flag explícito `--reclassify` (no implementado en este change).

**Rationale:** Idempotencia por defecto. Si el operador re-corre `classify` después de un run parcial, solo procesa el delta. Evita pisar clasificaciones manuales que pudiera haber hecho la co-directora.

### Score: probabilidad de la clase predicha

**Decisión:** `score_clasificacion` almacena `predict_proba(texto)[clase_predicha]` — la probabilidad máxima del clasificador para la clase ganadora.

**Rationale:** Permite filtrar por confianza en consultas RAG (e.g., `WHERE score_clasificacion > 0.7 AND clasificacion = 'femicidio'`). LR con `class_weight='balanced'` produce probabilidades razonablemente calibradas para este uso.

### Batch size 256 para classify

**Decisión:** `classify --batch-size 256` por default. El predictor procesa textos en batch con `pipeline.predict_proba(textos)`.

**Rationale:** El modelo TF-IDF + LR es muy liviano en memoria y velocidad. 256 es suficientemente grande para amortizar el overhead de la sesión SQLAlchemy sin cargar todas las 1558 noticias en memoria.

## Risks / Trade-offs

- **F1 macro < 0.80 por pocas muestras de `tentativa`:** con 19 ejemplos la varianza de CV es alta. Si no se alcanza el criterio, documentar el resultado y evaluar si ampliar el dataset con más etiquetas de `tentativa` es factible antes de la entrega del TF.
- **Deriva del modelo:** si se agrega nuevo corpus (extensión histórica), hay que re-etiquetar delta y re-entrenar. **Mitigación:** el spec ya prevé esto — el `DatasetSampler` + `train` son los dos comandos para el ciclo.
- **Modelo binario** en el archivo: `models/classifier.joblib` no está versionado en git. Si se pierde, se re-genera con `uv run python -m femiscraper train`. **Mitigación:** documentar en CLAUDE.md.

## Migration Plan

1. Agregar `scikit-learn` a `pyproject.toml` y correr `uv sync`.
2. Implementar `femiscraper/classifier/`.
3. Implementar subcomandos `train` y `classify` en `main.py`.
4. Correr `uv run python -m femiscraper train` → evaluar métricas de CV.
5. Si F1 macro ≥ 0.80: correr `uv run python -m femiscraper classify`.
6. Verificar en psql: `SELECT clasificacion, count(*) FROM noticias GROUP BY clasificacion`.
7. Decidir junto a co-directora si mantener embeddings de `irrelevante` o re-embebir solo `femicidio + tentativa` (ver nota en F3 spec).

**Rollback:** `UPDATE noticias SET clasificacion = 'sin_clasificar', score_clasificacion = NULL` si hay que revertir. Los embeddings no se tocan.
