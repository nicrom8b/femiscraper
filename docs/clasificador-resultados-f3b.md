# Nota técnica: Entrenamiento del clasificador automático de noticias

**Proyecto:** Sistema RAG+MCP para extracción de noticias sobre femicidios en Jujuy
**Alumno:** Jorge Justino Riera (LU 5575)
**Fecha:** 15 de junio de 2026
**Etapa:** F3b — Clasificación automática del corpus

---

## 1. Objetivo

Entrenar un clasificador automático que asigne a cada noticia del corpus una de tres clases: `femicidio`, `tentativa` o `irrelevante`. El modelo se aplica sobre las 1.558 noticias scraped de 10 medios digitales jujueños. El criterio de calidad establecido en el diseño del sistema es **F1 macro ≥ 0.80** en validación cruzada estratificada de 5 folds.

---

## 2. Dataset de entrenamiento

El dataset fue construido mediante muestreo estratificado con `DatasetSampler` (máximo 48 artículos por fuente) y etiquetado manualmente.

| Fuente | Artículos |
|---|---|
| eltribuno | 48 |
| somosjujuy | 48 |
| jujuyalmomento | 48 |
| pregon | 48 |
| todojujuy | 48 |
| quepasajujuy | 48 |
| jujuyaldia | 48 |
| elsubmarino | 32 |
| portaldelnorte | 17 |
| jujuynoticias | 13 |
| **Total** | **398** |

Distribución de clases resultante:

| Clase | N | % |
|---|---|---|
| `irrelevante` | 356 | 89.4% |
| `femicidio` | 23 | 5.8% |
| `tentativa` | 19 | 4.8% |

La distribución refleja la realidad del corpus: la sección policiales de los medios jujueños cubre mayoritariamente robos, accidentes y otros delitos. Los 42 casos positivos (`femicidio` + `tentativa`) representan el 10.6% del total.

---

## 3. Metodología

**Pipeline:** `TfidfVectorizer(ngram_range=(1,2), max_features=50.000, sublinear_tf=True)` + `LogisticRegression(class_weight='balanced', max_iter=1000, C=1.0)`.

**Feature:** concatenación de `titulo + " " + contenido` (longitud promedio: 1.055 caracteres). Sin preprocesamiento adicional — el IDF estadístico actúa como stopwords implícitas.

**Evaluación:** `StratifiedKFold(n_splits=5, shuffle=True, random_state=42)`. El parámetro `class_weight='balanced'` ajusta automáticamente los pesos de clase inverso a su frecuencia, compensando el desbalanceo 89/11.

---

## 4. Resultados

### 4.1 Métricas por fold (F1 macro)

| Fold | F1 macro | Precisión macro | Recall macro |
|---|---|---|---|
| 1 | 0.711 | 0.899 | 0.640 |
| 2 | 0.705 | 0.978 | 0.617 |
| 3 | 0.653 | 0.974 | 0.567 |
| 4 | 0.542 | 0.641 | 0.500 |
| 5 | 0.653 | 0.811 | 0.579 |
| **Promedio** | **0.653** | **0.861** | **0.580** |

### 4.2 Métricas por clase (predicción cruzada sobre todo el dataset)

| Clase | Precisión | Recall | F1 | Soporte |
|---|---|---|---|---|
| `femicidio` | 0.833 | 0.435 | 0.571 | 23 |
| `irrelevante` | 0.932 | 0.994 | 0.962 | 356 |
| `tentativa` | 1.000 | 0.316 | 0.480 | 19 |
| **macro avg** | **0.922** | **0.582** | **0.671** | 398 |
| weighted avg | 0.929 | 0.930 | 0.916 | 398 |

Accuracy global: **0.930** (métrica engañosa por el desbalanceo — no se usa como criterio).

---

## 5. Análisis

El clasificador presenta un patrón característico de **alta precisión, bajo recall** en las clases positivas:

- **`irrelevante`** es clasificada casi perfectamente (F1=0.962): hay 356 ejemplos, suficientes para aprender el vocabulario de robos, accidentes y otros hechos no vinculados a violencia de género.
- **`femicidio`** (F1=0.571): cuando el modelo predice esta clase, acierta en el 83.3% de los casos. Pero se pierde el 56.5% de los femicidios reales (recall=0.435). Con solo 23 ejemplos, el modelo no captura toda la variabilidad lexical del hecho.
- **`tentativa`** (F1=0.480): precisión perfecta (1.000) — no hay falsos positivos — pero el modelo solo detecta 6 de los 19 casos reales (recall=0.316). Con 19 ejemplos distribuidos en 5 folds, hay folds donde `tentativa` no aparece en entrenamiento.

La varianza entre folds es alta (F1 macro entre 0.542 y 0.711), lo cual confirma que el tamaño del dataset es insuficiente para una evaluación estable de las clases minoritarias.

**El F1 macro de 0.653 no alcanza el criterio de 0.80** fijado en el diseño.

---

## 6. Diagnóstico

El resultado era anticipado en el diseño del sistema: *"con 19 ejemplos de `tentativa` la varianza de CV es alta y el riesgo de overfitting es alto"*. El piso estimado para una evaluación estable era ~40 ejemplos por clase; solo `femicidio` se aproxima a ese umbral.

El problema no es el algoritmo — TF-IDF + LR con `class_weight='balanced'` es apropiado para este dominio. El cuello de botella es el tamaño del dataset de `tentativa`.

---

## 7. Opciones a evaluar con la directora

**a) Ampliar el etiquetado de `tentativa`**
Etiquetar ~21 ejemplos adicionales de `tentativa` para llegar a ~40. Requiere revisar manualmente artículos del corpus ya scraped que sean candidatos. Es la solución más robusta.

**b) Documentar la limitación y aceptar el resultado**
Reportar F1=0.653 como resultado real, explicar la causa estructural (corpus de 19 casos de tentativa en medios jujueños 2025), y usar el clasificador con la advertencia de que el recall en `tentativa` es bajo. Para el análisis del TF, los casos de `femicidio` tienen recall aceptable (0.435) y precisión alta (0.833).

**c) Colapsar `tentativa` en `femicidio`**
Tratar ambas clases como una sola (`violencia_extrema` o `caso_positivo`). Reduciría el problema a clasificación binaria con 42 ejemplos positivos, probablemente alcanzando F1 ≥ 0.80. Implica un cambio de criterio metodológico que requiere justificación académica.

---

## 8. Estado del sistema

El modelo fue guardado en `models/classifier.joblib` y está listo para aplicarse al corpus completo con `uv run python -m femiscraper.main classify`. La decisión sobre qué hacer con el resultado de la evaluación queda pendiente de la reunión con la Dra. Gómez.
