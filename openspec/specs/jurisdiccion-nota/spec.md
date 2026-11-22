# Jurisdicción de la nota Spec

## Purpose

Define la marca `fuera_de_jujuy`: cómo se completa, se reprocesa y se expone en el MCP.

## Requirements

### Requirement: Columna de jurisdicción
El modelo `Noticia` SHALL tener una columna `fuera_de_jujuy` booleana que admite NULL, creada por una migración Alembic. `true` SHALL significar que el hecho que cubre la nota ocurrió fuera de la provincia de Jujuy, `false` que ocurrió en Jujuy y `NULL` que no está determinado.

#### Scenario: la migración agrega la columna sin tocar los datos
- **WHEN** se aplica la migración sobre una base con noticias
- **THEN** todas las filas quedan con `fuera_de_jujuy` en NULL y `alembic check` no reporta diferencias con el modelo

### Requirement: La capa 2 completa la jurisdicción
`ResultadoExtraccion` SHALL incluir `fuera_de_jujuy: bool | None`. `persistir_extraccion` SHALL guardar el valor cuando el `tipo_caso` resultante es `femicidio`, `tentativa` o `contexto`, y SHALL dejar la columna en NULL cuando es `no_aplica` o una abstención. `resetear_extraccion_llm` SHALL devolver la columna a NULL.

#### Scenario: nota de contexto fuera de Jujuy
- **WHEN** el extractor devuelve `tipo_caso="contexto"` y `fuera_de_jujuy=true`
- **THEN** la nota queda con `fuera_de_jujuy` en true y sin campos UFEM

#### Scenario: rechazo de la capa 2
- **WHEN** el extractor devuelve `tipo_caso="no_aplica"` y `fuera_de_jujuy=true`
- **THEN** la nota queda con `fuera_de_jujuy` en NULL

#### Scenario: el modelo omite el campo
- **WHEN** la respuesta del LLM no trae `fuera_de_jujuy`
- **THEN** la extracción es válida y la columna queda en NULL

### Requirement: El prompt define la jurisdicción por el lugar del hecho
El prompt de la capa 2 SHALL pedir `fuera_de_jujuy` para los tres tipos de nota, SHALL indicar que cuenta el lugar del hecho y no el del juicio ni el origen de la víctima, y SHALL indicar `null` cuando el texto no permite ubicarlo. El prompt SHALL NOT pedir que las notas de otras provincias se dejen sin marcar.

#### Scenario: el prompt incluye el campo en el formato de salida
- **WHEN** se carga el prompt de la capa 2
- **THEN** el texto contiene `fuera_de_jujuy` en las reglas y en el ejemplo JSON, y no contiene «dejalo igual»

### Requirement: Reproceso de la jurisdicción
El CLI SHALL ofrecer un comando `jurisdiccion` que completa `fuera_de_jujuy` en las notas relevantes con `tipo_caso` `femicidio`, `tentativa` o `contexto` y `fuera_de_jujuy` en NULL, con una llamada al LLM que SHALL NOT modificar ninguna otra columna. SHALL aceptar `--limit`, `--dry-run` y `--hilos`. Una nota que falla SHALL NOT abortar el lote.

#### Scenario: dry-run
- **WHEN** se ejecuta `jurisdiccion --dry-run`
- **THEN** se informa la cantidad de notas pendientes y no se llama al LLM

#### Scenario: solo escribe la columna de jurisdicción
- **WHEN** el comando procesa una nota con `tipo_caso="femicidio"` y etiqueta manual
- **THEN** cambia `fuera_de_jujuy` y conserva `tipo_caso`, `llm_model`, los campos UFEM y `requiere_revision`

#### Scenario: una falla no aborta el lote
- **WHEN** el LLM falla en una de tres notas
- **THEN** las otras dos quedan marcadas y el resumen informa un error

### Requirement: El servidor MCP expone y filtra la jurisdicción
`NoticiaSnippet` SHALL incluir `fuera_de_jujuy: bool | None`. `buscar_noticias` y `listar_por_filtros` SHALL aceptar `fuera_de_jujuy: bool | None`: sin valor no se filtra; `false` SHALL devolver las notas con `fuera_de_jujuy` en false o NULL; `true` SHALL devolver solo las notas con `fuera_de_jujuy` en true. `estadisticas` SHALL informar la cantidad de notas relevantes fuera de Jujuy, en Jujuy y sin determinar.

#### Scenario: excluir otras provincias conserva las indeterminadas
- **WHEN** se invoca `listar_por_filtros(fuera_de_jujuy=false)` sobre notas con la columna en true, false y NULL
- **THEN** se devuelven las de false y NULL y no la de true

#### Scenario: solo otras provincias
- **WHEN** se invoca `listar_por_filtros(fuera_de_jujuy=true)`
- **THEN** se devuelven solo las notas con la columna en true

#### Scenario: la nota devuelta trae el campo
- **WHEN** una búsqueda devuelve una nota marcada fuera de Jujuy
- **THEN** el resultado incluye `fuera_de_jujuy: true`
