## ADDED Requirements

### Requirement: Dominio restringido a noticias relevantes

El sub-clasificador SHALL operar únicamente sobre noticias con `clasificacion = 'relevante'`. SHALL NOT escribir `tipo_caso` ni `score_tipo_caso` en noticias `irrelevante` o `sin_clasificar`, preservando la invariante `tipo_caso IS NOT NULL ⟹ clasificacion = 'relevante'`.

#### Scenario: sólo se seleccionan relevantes sin sub-clasificar
- **WHEN** se pide la cola de candidatos
- **THEN** contiene exactamente las noticias con `clasificacion = 'relevante' AND tipo_caso IS NULL`

#### Scenario: una noticia irrelevante nunca recibe tipo_caso
- **WHEN** se ejecuta `subclassify` sobre un corpus que contiene noticias `irrelevante`
- **THEN** ninguna de ellas cambia su `tipo_caso`, que permanece `NULL`

### Requirement: Abstención por confianza

El sub-clasificador SHALL asignar `tipo_caso` sólo cuando la probabilidad máxima entre las tres clases alcance `umbral`. Si no lo alcanza, SHALL dejar `tipo_caso = NULL` y SHALL registrar igualmente la probabilidad máxima en `score_tipo_caso`, de modo que la noticia quede ordenable en la cola de revisión manual.

#### Scenario: predicción confiada asigna etiqueta
- **WHEN** la probabilidad máxima de una noticia es 0.87 y el umbral es 0.70
- **THEN** se escribe el `tipo_caso` correspondiente y `score_tipo_caso = 0.87`

#### Scenario: predicción dudosa se abstiene pero deja rastro
- **WHEN** la probabilidad máxima de una noticia es 0.52 y el umbral es 0.70
- **THEN** `tipo_caso` permanece `NULL` y `score_tipo_caso = 0.52`

#### Scenario: umbral 0 desactiva la abstención
- **WHEN** se invoca con `umbral = 0.0`
- **THEN** toda noticia candidata recibe la clase de máxima probabilidad (comportamiento argmax)

### Requirement: Las etiquetas manuales no se sobrescriben

El sub-clasificador SHALL NOT modificar `tipo_caso` en noticias que ya lo tienen asignado, independientemente de lo que prediga el modelo. Las 73 anotaciones manuales SHALL permanecer intactas.

#### Scenario: una noticia ya etiquetada a mano se saltea
- **WHEN** una noticia tiene `tipo_caso = 'femicidio'` y el modelo predice `contexto` con alta confianza
- **THEN** su `tipo_caso` sigue siendo `femicidio` y no se escribe `score_tipo_caso`

### Requirement: Entrenamiento desde dataset versionado

El entrenador SHALL leer las etiquetas de `dataset_tipo_caso.csv`, con las clases `femicidio`, `tentativa` y `contexto`. SHALL rechazar con error explícito un dataset que contenga otras clases o que carezca de ejemplos de alguna de las tres.

#### Scenario: dataset válido entrena y persiste el modelo
- **WHEN** se entrena con un CSV que contiene las tres clases
- **THEN** se guarda el artefacto en la ruta de salida y se devuelven las métricas de evaluación

#### Scenario: dataset con clase faltante es rechazado
- **WHEN** el CSV no contiene ningún ejemplo de `tentativa`
- **THEN** el entrenamiento falla con un mensaje que nombra la clase ausente

### Requirement: Evaluación con métricas de precisión y cobertura

La evaluación SHALL reportar, por validación cruzada estratificada: **cobertura** (fracción de noticias no abstenidas), **precisión por clase** sobre las no abstenidas, **matriz de confusión 3×3** y **F1 macro**. La dispersión entre folds SHALL reportarse junto a cada promedio.

#### Scenario: la evaluación reporta cobertura y precisión por clase
- **WHEN** se evalúa un modelo entrenado con un umbral de abstención dado
- **THEN** el resultado incluye cobertura, precisión de cada una de las tres clases, la matriz de confusión y el F1 macro con su desvío entre folds

#### Scenario: el umbral se calibra sin mirar el fold de evaluación
- **WHEN** se calibra el umbral de abstención
- **THEN** la selección ocurre en un fold interno y la métrica reportada se mide sobre el fold externo intacto

### Requirement: Reversibilidad de la sub-clasificación automática

Las filas escritas por el modelo SHALL ser distinguibles de las anotadas a mano por tener `score_tipo_caso IS NOT NULL`, de modo que la sub-clasificación automática pueda revertirse íntegramente sin afectar las anotaciones manuales.

#### Scenario: revertir lo automático conserva lo manual
- **WHEN** se limpian las filas con `score_tipo_caso IS NOT NULL`
- **THEN** las 73 noticias anotadas a mano conservan su `tipo_caso`
