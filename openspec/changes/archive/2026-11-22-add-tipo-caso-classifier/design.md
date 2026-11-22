# Design — add-tipo-caso-classifier

## Contexto: por qué la capa 2 es un problema distinto (y más fácil) que la capa 1

La capa 1 tuvo que encontrar 70 noticias relevantes entre 398 (prevalencia 0,176), aprendiendo una **disyunción de tres campos léxicos** heterogéneos —femicidio, tentativa y contexto comparten poco vocabulario entre sí— frente a una clase negativa masiva y diversa. Ese desbalance fue el problema central de F3b.

La capa 2 opera en un mundo distinto:

| | Capa 1 (`clasificacion`) | Capa 2 (`tipo_caso`) |
|---|---|---|
| Dominio | 3.224 noticias, cualquier tema | 689 relevantes, un solo tema |
| Balance | 70 / 328 (0,176) | 24 / 21 / 28 (~0,33 c/u) |
| Qué separa | Tema vs. no-tema | Tipo de hecho dentro del tema |
| Señal léxica | Difusa (disyunción) | Contrastante entre clases |

Las clases están **casi balanceadas** y sus vocabularios se oponen de forma nítida: `contexto` habla de marchas, leyes, jornadas y campañas; `femicidio` de "asesinada", "hallada sin vida", "detuvieron al femicida"; `tentativa` de "sobrevivió", "está internada", "intentó matarla". Es un problema mejor planteado que el de la capa 1, con menos datos.

**El límite real es el tamaño de muestra: 73 ejemplos, ~24 por clase.** Eso condiciona todo el diseño de abajo.

## Decisión 1 — La fuente de verdad del dataset es la DB, no el CSV

`dataset_labels_binario.csv` tiene 70 filas `relevante`, pero su columna granular `etiqueta` está desactualizada: 27 rescatadas todavía dicen `irrelevante` (tarea A2, nunca aplicada). Además, las 3 VG de Palpalá se etiquetaron directamente en la DB y **no están en el CSV**.

Tras el re-etiquetado del 2026-08-16 (F3b §11.9), la DB tiene las 73 correctas. Por eso:

- Se **exporta** `dataset_tipo_caso.csv` desde la DB y se versiona → artefacto reproducible y citable en F9.
- Se **sincroniza** `dataset_labels_binario.csv` (A2) para que la columna granular deje de contradecir a la binaria.

**Alternativa descartada:** entrenar leyendo la DB directamente. Haría el entrenamiento no reproducible fuera del entorno con Postgres poblado y rompería la paridad con la capa 1, que entrena desde CSV.

## Decisión 2 — Abstención en lugar de argmax

El sub-clasificador **no asigna etiqueta cuando no está seguro**: deja `tipo_caso = NULL` y guarda `score_tipo_caso`.

La razón es que **el costo de los errores se invierte respecto de la capa 1**. En la capa 1 (§9.4) un falso negativo era una noticia irrecuperable y un falso positivo era ruido tolerable, así que se priorizó recall bajando el umbral a 0,45. Acá pasa lo contrario:

- Un `femicidio` mal asignado **infla el conteo de femicidios**, que es la cifra central del informe y del proyecto Siempre Vivas. Es un error que contamina un resultado sustantivo.
- Una noticia que queda en `NULL` simplemente sigue como está hoy — no se pierde nada, entra igual al índice RAG por la capa 1.

Con la asimetría invertida, **la precisión manda y la abstención es gratis**. El modelo funciona como un asistente de anotación: propone para las claras, se calla en las dudosas.

Consecuencia deseable: la cobertura de `tipo_caso` crece de forma incremental y auditable, en vez de saltar a 689 filas de calidad desconocida.

## Decisión 3 — Umbral de abstención calibrado, no elegido a ojo

`UMBRAL_TIPO_CASO` se fija **maximizando cobertura sujeta a un piso de precisión**, no maximizando F1. Objetivo: precisión ≥ 0,90 por clase sobre las predicciones no-abstenidas.

Se reutiliza la maquinaria de `femiscraper/classifier/calibracion.py` (barrido + CV anidada) adaptada a multiclase, para no repetir el error de F3b §10.2 de elegir el corte mirando la métrica reportada.

Métricas a reportar, todas con el caveat de n=73:

- **Cobertura**: fracción de relevantes que reciben etiqueta (no abstenidas).
- **Precisión por clase** sobre las no-abstenidas.
- **Matriz de confusión** 3×3 — importa especialmente la confusión `femicidio` ↔ `tentativa`, que es la que corrompe estadísticas.
- **F1 macro** como referencia comparable con F3b §3.

> [!warning] Con ~24 ejemplos por clase, la CV es ruidosa
> Reportar dispersión entre folds, igual que en F3b §11.6. Si la precisión de `femicidio` no llega a 0,90 con cobertura razonable, la conclusión defendible es "la capa 2 automática no es viable con este volumen de anotación" — un resultado negativo válido para el informe, no un fracaso.

## Decisión 4 — Dominio restringido por construcción

El sub-clasificador nunca ve noticias `irrelevante`. Dos motivos:

1. **Corrección**: preserva la invariante `tipo_caso IS NOT NULL ⟹ clasificacion = 'relevante'` sin necesidad de un constraint.
2. **Rendimiento del modelo**: entrenar sobre relevantes y predecir sobre relevantes mantiene la distribución de train y de inferencia alineadas. Si se le pasaran irrelevantes, tendría que inventar una cuarta categoría implícita.

La consulta de candidatos es `clasificacion = 'relevante' AND tipo_caso IS NULL` → 616 hoy.

## Decisión 5 — No se toca la capa 1

Explícitamente fuera de alcance: el modelo binario, el umbral 0,45, el filtro de indexación de F4 y los embeddings existentes. La capa 2 escribe **una columna nueva** y no altera qué entra al índice RAG.

Esto mantiene el cambio reversible: un `UPDATE noticias SET tipo_caso = NULL, score_tipo_caso = NULL WHERE score_tipo_caso IS NOT NULL` deshace toda la sub-clasificación automática sin tocar las 73 manuales.

## Riesgos

| Riesgo | Mitigación |
|---|---|
| 73 ejemplos son pocos para 3 clases | Abstención + piso de precisión; si no se alcanza, se documenta como resultado negativo (ver Decisión 3) |
| Confusión `femicidio` ↔ `tentativa` | Ambas comparten vocabulario de violencia letal. Se reporta la matriz de confusión aparte y, si hace falta, se sube el umbral sólo para esas dos clases |
| El modelo aprende el sesgo del anotador | Es la misma limitación que la capa 1, ya documentada en el protocolo de etiquetado (§9.5). Se cita igual |
| `models/subclassifier.joblib` no versionado | Mismo criterio que la capa 1: gitignored, regenerable desde `dataset_tipo_caso.csv`, con el comando documentado en CLAUDE.md |

## Alternativas consideradas

- **Reglas por keywords** en lugar de modelo. Más simple y más transparente, pero frágil ante el fraseo de los medios ("la halló sin vida su pareja" no contiene "femicidio") y sin métricas defendibles para el informe. Descartada como solución principal; sigue siendo útil como *baseline* de comparación.
- **Embeddings como features** en lugar de TF-IDF. Prometedor con pocos ejemplos, y ya hay 5 embedders integrados en F4. Se deja fuera para no acoplar este change a la decisión pendiente de modelo definitivo (tarea B4). Anotado como mejora posterior.
- **Sub-clasificar todo el corpus sin abstención**. Maximiza cobertura y destruye la confiabilidad del conteo de femicidios. Descartada por la Decisión 2.
