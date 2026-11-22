## ADDED Requirements

### Requirement: Origen del tipo_caso
`noticias.tipo_caso_origen` SHALL valer `llm` o `manual` (NOT NULL, default `llm`). La migración `0012` SHALL marcar `manual` a las noticias con `llm_model IS NULL` y `tipo_caso IS NOT NULL`, sin cambiar ningún otro campo.

#### Scenario: la convención anterior pasa a explícita
- **WHEN** se aplica la migración sobre una base con 73 doradas (`llm_model IS NULL`, `tipo_caso` cargado) y notas extraídas por el LLM
- **THEN** las 73 quedan `manual` y las extraídas quedan `llm`

### Requirement: Cada revisión queda registrada con su valor anterior y su origen
`NoticiaRepository.registrar_revision` SHALL, en una transacción, insertar una fila en `revisiones_capa2` con el estado anterior de la nota (`clasificacion`, `tipo_caso`, `fuera_de_jujuy`, `llm_model`, `score_tipo_caso`, `requiere_revision`), el estado nuevo, la acción (`corregir` | `confirmar`), el origen de la revisión (`muestra_aleatoria` | `cola_priorizada` | `puntual`), la semilla cuando el origen es `muestra_aleatoria`, quién revisó, cuándo y una nota opcional; y aplicar el cambio a la nota. Toda revisión SHALL dejar `tipo_caso_origen = 'manual'`, `llm_model = NULL`, `llm_fecha_extraccion = NULL`, `score_tipo_caso = NULL` y `requiere_revision = false`.

#### Scenario: corregir una duda
- **WHEN** se corrige a `tentativa` una nota `relevante` con `tipo_caso = NULL` y `requiere_revision = true` extraída por el LLM
- **THEN** la nota queda `tentativa`, `manual`, sin `llm_model` y con `requiere_revision = false`
- **AND** la revisión guarda `tipo_caso_anterior = NULL`, `requiere_revision_anterior = true` y el `llm_model` anterior

#### Scenario: devolver un rechazo
- **WHEN** se corrige a `contexto` una nota `irrelevante` con `tipo_caso = 'no_aplica'`, con `fuera_de_jujuy = true`
- **THEN** la nota queda `relevante`, `contexto`, `fuera_de_jujuy = true`, sin campos UFEM y sin indexar (`embedding_at IS NULL`), de modo que la próxima ingesta la indexa
- **AND** la revisión guarda `clasificacion_anterior = 'irrelevante'` y `tipo_caso_anterior = 'no_aplica'`

#### Scenario: rechazar una nota a mano
- **WHEN** se corrige a `no_aplica` una nota `relevante` indexada
- **THEN** queda `irrelevante`, sin fragmentos, con `embedding_at IS NULL` y `fuera_de_jujuy = NULL`

#### Scenario: confirmar un rechazo
- **WHEN** se confirma una nota `no_aplica`
- **THEN** sigue `irrelevante` y `no_aplica`, pasa a `manual` y la revisión registra la acción `confirmar`

#### Scenario: validaciones
- **WHEN** se confirma una nota que no está en `no_aplica`, o se corrige una nota `irrelevante` que no es un rechazo, o se registra `origen = muestra_aleatoria` sin semilla
- **THEN** la operación falla sin modificar la nota ni registrar la revisión

### Requirement: Colas de revisión
`cola_dudas()` SHALL devolver las relevantes con `requiere_revision = true` y origen `llm`: primero sin `tipo_caso`, después `femicidio`, `tentativa` y `contexto`, y dentro de cada grupo por `fecha` descendente. `cola_rechazos()` SHALL devolver las `no_aplica` con origen `llm`, ordenadas por `score_clasificacion` descendente.

#### Scenario: una nota revisada sale de su cola
- **WHEN** se corrige o confirma una nota de una cola
- **THEN** ya no aparece en esa cola

### Requirement: Muestra aleatoria reproducible de rechazos
`muestra_rechazos(semilla, n)` SHALL devolver `n` rechazos con origen `llm` ordenados por `md5(id || ':' || semilla)`: la misma semilla sobre el mismo universo da la misma muestra.

#### Scenario: misma semilla, misma muestra
- **WHEN** se pide dos veces la muestra con `semilla = 42` y `n = 5` sin cambios en la base
- **THEN** ambas devuelven los mismos ids en el mismo orden
- **AND** con otra semilla la muestra difiere

### Requirement: Indicadores con la tasa de rechazos erróneos por origen
Los indicadores SHALL informar: proporción de dudas sobre relevantes; rechazos revisados, confirmados y devueltos **por origen**; la tasa de rechazos erróneos (devueltos / revisados) con IC exacto 95 % (Clopper-Pearson) calculada **solo** sobre `origen = muestra_aleatoria`; y la matriz `tipo_caso_anterior` × `tipo_caso_nuevo`.

#### Scenario: intervalo exacto
- **WHEN** hay 30 rechazos revisados de una muestra aleatoria y 2 fueron devueltos
- **THEN** la tasa es 6,7 % con IC 95 % de 0,8 % a 22,1 %

#### Scenario: la cola priorizada no entra en la tasa
- **WHEN** además hay 10 rechazos revisados desde la cola priorizada, todos devueltos
- **THEN** la tasa de la muestra aleatoria sigue siendo 2/30 y los de la cola se informan aparte

### Requirement: El set dorado v1 queda congelado
La exportación de correcciones SHALL escribir en un archivo distinto de `dataset_tipo_caso.csv`, con sus mismas columnas y la última revisión por nota, y SHALL negarse a escribir sobre `dataset_tipo_caso.csv`.

#### Scenario: no pisa las 73
- **WHEN** se pide exportar con `--salida dataset_tipo_caso.csv`
- **THEN** falla con un error claro y el archivo no cambia
