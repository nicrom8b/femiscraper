# LLM Extraction Spec

## Purpose

Define la capa 2 por LLM: extracción de `tipo_caso` y campos UFEM, abstención, protección de etiquetas manuales, evaluación contra las doradas y reversibilidad.

## Requirements

### Requirement: Extracción LLM de tipo_caso y campos UFEM

El sistema SHALL exponer un extractor que, dado el texto (título + contenido) de una noticia, devuelva un JSON estructurado con `tipo_caso` (`femicidio`/`tentativa`/`contexto`) y, condicionalmente, los campos UFEM. SHALL operar sobre noticias con `clasificacion = 'relevante'`. La salida SHALL validarse contra un esquema (Pydantic) antes de persistir.

#### Scenario: noticia insumo relevante produce JSON completo
- **WHEN** se procesa una noticia `relevante` que describe un femicidio consumado
- **THEN** se devuelve `tipo_caso = 'femicidio'` y los campos UFEM poblados (víctima, agresor, vínculo, modalidad, lugar, estado judicial)

#### Scenario: noticia de contexto no exige campos UFEM
- **WHEN** se procesa una noticia `relevante` de contexto (marcha, ley, estadística)
- **THEN** se devuelve `tipo_caso = 'contexto'` y los campos UFEM vacíos/ausentes, sin error

#### Scenario: salida fuera de esquema se rechaza
- **WHEN** el LLM devuelve un JSON que no valida contra el esquema (tipo inválido, valor fuera de enum, estructura faltante)
- **THEN** el extractor falla esa noticia individual y la registra, sin abortar el lote

### Requirement: Abstención por confianza

El extractor SHALL incluir un campo de confianza en cada resultado. Si la confianza es menor a `umbral`, SHALL marcar `requiere_revision = True` y NO escribir `tipo_caso` (queda `NULL`), conservando la noticia en la cola de revisión manual. El score se persiste en `score_tipo_caso`.

#### Scenario: confianza alta asigna etiqueta
- **WHEN** la confianza del modelo es 0.9 y el umbral es 0.7
- **THEN** se escribe `tipo_caso` y `score_tipo_caso = 0.9`

#### Scenario: confianza baja se abstiene y deja rastro
- **WHEN** la confianza del modelo es 0.5 y el umbral es 0.7
- **THEN** `tipo_caso` permanece `NULL`, `score_tipo_caso = 0.5` y `requiere_revision = True`

### Requirement: Las etiquetas manuales no se sobrescriben sin flag

El extractor SHALL NOT reescribir `tipo_caso` en noticias que ya lo tienen (las 73 anotadas a mano), salvo que se invoque con un flag explícito de sobrescritura. SHALL NOT escribir `tipo_caso` en noticias `irrelevante`, preservando la invariante `tipo_caso IS NOT NULL ⟹ clasificacion = 'relevante'`.

#### Scenario: noticia manual intacta
- **WHEN** una noticia tiene `tipo_caso = 'femicidio'` y el modelo predice `contexto` con alta confianza, y no se pasa el flag
- **THEN** su `tipo_caso` sigue siendo `femicidio`

#### Scenario: irrelevante nunca recibe tipo_caso
- **WHEN** se ejecuta el extractor sobre un corpus con noticias `irrelevante`
- **THEN** ninguna de ellas cambia su `tipo_caso`

### Requirement: Evaluación contra etiquetas doradas

La evaluación SHALL medir el extractor contra el dataset etiquetado (`dataset_tipo_caso.csv`, 73 noticias): precisión por clase sobre las no-abstenidas, cobertura (fracción no abstenida) y F1 macro. SHALL reportarse también la calidad de los campos UFEM extraídos sobre una muestra de las 73 (P/R de víctima y agresor). La evaluación SHALL ser reproducible (misma temperatura, mismo prompt versionado, fecha y modelo registrados).

#### Scenario: reporte de evaluación documenta clasificación y UFEM
- **WHEN** se evalúa el extractor contra las 73
- **THEN** el resultado incluye cobertura, precisión por clase, F1 macro y P/R de campos UFEM sobre la muestra

### Requirement: Reproducibilidad del prompt y del modelo

El sistema SHALL versionar el prompt de extracción (archivo en el repo) y exponer en settings el modelo y la URL del proveedor. SHALL persistir en la noticia el modelo usado (`llm_model`) y la fecha de extracción, para auditar qué generó cada campo.

#### Scenario: corrida auditable
- **WHEN** se extrae una noticia con el modelo `openai/deepseek-v4-flash`
- **THEN** se registra el modelo y la fecha en la fila, y el prompt usado está versionado en el repo

### Requirement: Reversibilidad

Las filas escritas por el extractor SHALL ser distinguibles de las anotaciones manuales por `score_tipo_caso IS NOT NULL` y `llm_model IS NOT NULL`, de modo que la extracción automática pueda revertirse sin afectar las 73 manuales.

#### Scenario: revertir lo automático conserva lo manual
- **WHEN** se limpian las filas con `score_tipo_caso IS NOT NULL`
- **THEN** las 73 anotaciones a mano conservan su `tipo_caso` y sus campos UFEM
