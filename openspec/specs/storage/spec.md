# Storage Spec

## Purpose

Requisitos verificables de la capa de persistencia (`NoticiaRepository`, columnas y tablas). Complementa la descripción narrativa de `openspec/specs/storage.md`.

## Requirements

### Requirement: NoticiaRepository.buscar_texto acepta limit

El sistema SHALL extender la signature actual de `buscar_texto` a `buscar_texto(termino: str, limit: int | None = None) -> list[Noticia]`. Cuando `limit` es `None` SHALL preservar el comportamiento previo (sin limit, devuelve todas las coincidencias). Cuando `limit` es un int positivo SHALL aplicar `.limit(limit)` al query. Esto preserva backwards-compatibility con los callers existentes que no pasan `limit`.

#### Scenario: sin limit devuelve todas las coincidencias
- **WHEN** existen 50 matches y se invoca `repo.buscar_texto("foo")` (sin limit)
- **THEN** se retornan los 50

#### Scenario: con limit acota el resultado
- **WHEN** existen 50 matches y se invoca `repo.buscar_texto("foo", limit=10)`
- **THEN** se retornan exactamente 10

### Requirement: NoticiaRepository.obtener_por_id devuelve una noticia por su PK o None

El sistema SHALL extender `NoticiaRepository` con `obtener_por_id(id: int) -> Noticia | None`. SHALL usar `self._session.get(Noticia, id)` para hacer fetch eficiente por primary key. SHALL retornar la instancia `Noticia` completa si existe, o `None` si no.

#### Scenario: id existente retorna la Noticia
- **WHEN** la DB tiene una noticia con `id=847` y se invoca `repo.obtener_por_id(847)`
- **THEN** se retorna una instancia `Noticia` con `id == 847` y todos sus campos cargados

#### Scenario: id inexistente retorna None
- **WHEN** no hay ninguna noticia con `id=999999` y se invoca `repo.obtener_por_id(999999)`
- **THEN** se retorna `None` sin levantar excepción

### Requirement: NoticiaRepository.agregados devuelve conteos por clasificación, fuente y departamento

El sistema SHALL extender `NoticiaRepository` con `agregados(fecha_desde: date | None = None, fecha_hasta: date | None = None) -> dict[str, Any]`. SHALL retornar un dict con la forma:

```python
{
    "total": int,
    "por_clasificacion": dict[str, int],
    "por_fuente": dict[str, int],
    "por_departamento": dict[str, int],
}
```

SHALL aplicar los filtros `fecha_desde` y `fecha_hasta` (cuando no-None) a las 4 agregaciones de manera consistente. SHALL omitir entradas con count 0 de cada dict (e.g. si ninguna noticia tiene departamento=null, no aparece `null` como clave). SHALL ejecutar las agregaciones de forma eficiente (idealmente un solo query con CTEs o sub-selects, pero múltiples queries son aceptables si la performance lo permite).

#### Scenario: sin rango cuenta todo el corpus
- **WHEN** la DB tiene 100 noticias (60 femicidio, 40 irrelevante) y se invoca `repo.agregados()`
- **THEN** `total == 100`, `por_clasificacion["femicidio"] == 60`, `por_clasificacion["irrelevante"] == 40`

#### Scenario: con rango filtra y cuenta solo lo del rango
- **WHEN** se invoca `repo.agregados(fecha_desde=date(2025, 1, 1), fecha_hasta=date(2025, 12, 31))`
- **THEN** el resultado cuenta solo noticias con `fecha` en 2025

#### Scenario: corpus vacío en el rango retorna ceros
- **WHEN** no hay noticias en el rango pedido
- **THEN** `total == 0` y los 3 dicts son `{}` (vacíos, no con claves en 0)

#### Scenario: agregados es consistente con el total
- **WHEN** se invoca `repo.agregados()` sobre un corpus
- **THEN** `sum(por_clasificacion.values()) == total` (toda noticia tiene clasificación)
- **AND** `sum(por_fuente.values()) == total` (toda noticia tiene fuente)

### Requirement: NoticiaRepository.listar_por_filtros expone consulta por metadatos estructurados

El sistema SHALL extender `NoticiaRepository` con:

```
listar_por_filtros(
    fuente: str | None = None,
    departamento: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    clasificacion: list[str] | None = None,
    limit: int = 50,
) -> list[Noticia]
```

SHALL aplicar cada filtro no-None a un query base sobre `Noticia` combinándolos con AND, y SHALL aplicar `.limit(limit)` antes de ejecutar. SHALL ordenar por `fecha DESC` para devolver primero las más recientes. SHALL retornar lista (posiblemente vacía).

#### Scenario: filtra por fuente
- **WHEN** se invoca `repo.listar_por_filtros(fuente="pregon", limit=10)`
- **THEN** todas las noticias retornadas tienen `fuente == "pregon"`

#### Scenario: combina varios filtros con AND
- **WHEN** se invoca `repo.listar_por_filtros(fuente="todojujuy", clasificacion=["femicidio"], fecha_desde=date(2024,1,1))`
- **THEN** todas las noticias matchean los 3 filtros simultáneamente

#### Scenario: limit acota el resultado
- **WHEN** existen 100 matches y se pide `limit=5`
- **THEN** `len(result) == 5`

#### Scenario: ordenado por fecha descendente
- **WHEN** se invoca `repo.listar_por_filtros(fuente="pregon", limit=10)`
- **THEN** el resultado está ordenado por `fecha` descendente

### Requirement: buscar_por_similitud acepta listas en clasificacion y fuente
`NoticiaRepository.buscar_por_similitud(vec, top_k, filtros)` SHALL aceptar que los valores de `filtros["clasificacion"]` y `filtros["fuente"]` sean `str` (escalar, comportamiento previo) O `list | tuple | set | frozenset` (multi-valor). Cuando se pasa una colección, SHALL usar `Noticia.clasificacion.in_(list(val))` en lugar de `==`. Cuando se pasa un escalar, SHALL mantener el comportamiento previo (`== val`). Los filtros `fecha_desde` y `fecha_hasta` no cambian.

#### Scenario: filtro clasificacion con lista incluye múltiples valores
- **WHEN** `buscar_por_similitud(vec, top_k=10, filtros={"clasificacion": ["femicidio", "tentativa"]})`
- **THEN** sólo se retornan noticias con `clasificacion IN ('femicidio', 'tentativa')`

#### Scenario: filtro fuente con lista incluye múltiples fuentes
- **WHEN** `buscar_por_similitud(vec, top_k=10, filtros={"fuente": ["todojujuy", "pregon"]})`
- **THEN** sólo se retornan noticias con `fuente IN ('todojujuy', 'pregon')`

#### Scenario: filtro escalar (comportamiento previo) sigue funcionando
- **WHEN** `buscar_por_similitud(vec, top_k=5, filtros={"clasificacion": "femicidio"})`
- **THEN** sólo se retornan noticias con `clasificacion = 'femicidio'` (sin cambio)

#### Scenario: filtros fecha siguen funcionando con lista de clasificacion
- **WHEN** `buscar_por_similitud(vec, top_k=5, filtros={"clasificacion": ["femicidio"], "fecha_desde": date(2025, 1, 1)})`
- **THEN** se aplican ambos filtros: clasificacion IN + fecha >=

### Requirement: Persistencia del resultado de extracción

`NoticiaRepository` SHALL persistir un resultado de extracción LLM en una sola operación: `tipo_caso` (nullable), `score_tipo_caso`, `llm_model`, `llm_fecha_extraccion`, campos UFEM (JSONB `victimas`/`agresores`/`lugares` y columnas `vinculo`, `modalidad`, `lugar_tipo`, `departamento`, `municipio`, `denuncias_previas`, `estado_judicial`). SHALL NOT sobrescribir `tipo_caso` cuando ya existe a menos que `force=True`.

#### Scenario: persiste clasificación y campos UFEM juntos
- **WHEN** un resultado incluye `tipo_caso` y campos UFEM
- **THEN** se escriben todos en una transacción, registrando modelo y fecha

#### Scenario: abstención persiste score sin tipo_caso
- **WHEN** un resultado es abstenido (`requiere_revision=True`)
- **THEN** `tipo_caso` queda `NULL`, pero `score_tipo_caso`, `llm_model` y `llm_fecha_extraccion` se escriben

#### Scenario: no sobrescribe manual sin force
- **WHEN** una noticia tiene `tipo_caso` manual y se persiste un resultado sin `force`
- **THEN** no se modifica `tipo_caso` ni sus campos UFEM

### Requirement: Cola de noticias relevantes para extracción LLM

`NoticiaRepository` SHALL exponer un método que devuelva las noticias con `clasificacion = 'relevante'` para alimentar la extracción LLM, en lotes, opcionalmente restringido a las aún sin `tipo_caso` (cola de candidatos) o por límite. SHALL excluir `irrelevante` y `sin_clasificar`.

#### Scenario: la cola excluye irrelevantes
- **WHEN** se consulta la cola
- **THEN** ninguna noticia con `clasificacion <> 'relevante'` está incluida

#### Scenario: la cola puede restringirse a sin-sub-clasificar
- **WHEN** se consulta la cola con `solo_sin_tipo_caso=True`
- **THEN** solo aparecen noticias con `tipo_caso IS NULL`

### Requirement: Tabla noticia_fragmentos guarda un vector por fragmento
El sistema SHALL crear por migración Alembic la tabla `noticia_fragmentos` con las columnas `id` (PK), `noticia_id` (FK a `noticias.id`, `ON DELETE CASCADE`, NOT NULL), `orden` (entero, NOT NULL), `texto` (TEXT, NOT NULL), `embedding` (`vector(settings.EMBEDDING_DIM)`, NOT NULL) y `embedding_model` (VARCHAR(100), NOT NULL), con restricción única sobre `(noticia_id, orden)` y un índice HNSW sobre `embedding` con `vector_cosine_ops`, `m = 16` y `ef_construction = 64`. La migración SHALL NOT modificar ni borrar datos de `noticias`. El `downgrade` SHALL eliminar la tabla y su índice.

#### Scenario: Migración crea tabla e índice
- **WHEN** se aplica `alembic upgrade head` sobre una base en la revisión `0008`
- **THEN** existe la tabla `noticia_fragmentos` con su índice HNSW
- **AND** `noticias.embedding` conserva sus valores

#### Scenario: Borrar una nota borra sus fragmentos
- **WHEN** se elimina una fila de `noticias` que tiene 3 fragmentos
- **THEN** sus 3 filas de `noticia_fragmentos` se eliminan

#### Scenario: Orden duplicado se rechaza
- **WHEN** se insertan dos fragmentos con el mismo `noticia_id` y `orden`
- **THEN** la base rechaza la segunda inserción

### Requirement: guardar_fragmentos reemplaza los fragmentos de una nota
`NoticiaRepository.guardar_fragmentos(id, fragmentos, model)` SHALL recibir una lista de pares `(texto, vector)`, eliminar los fragmentos previos de la nota, insertar los nuevos con `orden` consecutivo desde 0 y escribir `embedding_model` y `embedding_at` en la nota. SHALL levantar `ValueError` si algún vector no tiene `settings.EMBEDDING_DIM` componentes o si la lista está vacía, sin modificar la base.

#### Scenario: Reemplazo completo
- **WHEN** una nota tiene 4 fragmentos y se llama `guardar_fragmentos` con 2
- **THEN** la nota queda con exactamente 2 fragmentos, de `orden` 0 y 1

#### Scenario: Dimensión incorrecta
- **WHEN** se llama `guardar_fragmentos` con un vector de 1.024 componentes y `settings.EMBEDDING_DIM == 768`
- **THEN** se levanta `ValueError`
- **AND** los fragmentos previos de la nota no cambian

### Requirement: quitar_del_indice elimina fragmentos y estado de indexado
`NoticiaRepository` SHALL eliminar los fragmentos de una nota y poner en `NULL` sus campos `embedding`, `embedding_model` y `embedding_at` en todo camino que saque la nota del índice, incluido `persistir_extraccion` cuando `tipo_caso == "no_aplica"`.

#### Scenario: no_aplica saca la nota del índice
- **WHEN** `persistir_extraccion` asigna `tipo_caso="no_aplica"` a una nota con 3 fragmentos
- **THEN** la nota queda sin fragmentos y con `embedding_at IS NULL`
- **AND** `buscar_por_similitud` deja de devolverla

### Requirement: pendientes_de_embedding usa el estado de indexado
`NoticiaRepository.pendientes_de_embedding(include_unclassified=False, reindexar=False)` SHALL devolver las notas `relevante` (más `sin_clasificar` con la opción) con `embedding_at IS NULL`. Con `reindexar=True` SHALL devolver todas las notas de esas clasificaciones, estén o no indexadas.

#### Scenario: Nota con vector viejo y sin fragmentos está pendiente tras limpiar embedding_at
- **WHEN** una nota `relevante` tiene `embedding IS NOT NULL` y `embedding_at IS NULL`
- **THEN** `pendientes_de_embedding()` la devuelve

#### Scenario: Reindexar incluye las indexadas
- **WHEN** hay 10 notas `relevante` indexadas y 2 pendientes
- **THEN** `pendientes_de_embedding(reindexar=True)` devuelve 12

### Requirement: buscar_por_similitud devuelve notas puntuadas por su mejor fragmento
Con `settings.FRAGMENTOS_ACTIVOS == True`, `NoticiaRepository.buscar_por_similitud(query_vec, top_k, filtros)` SHALL buscar sobre `noticia_fragmentos` y devolver `list[tuple[Noticia, float]]` con a lo sumo `top_k` notas distintas, ordenadas por distancia ascendente, donde la distancia de una nota es la menor distancia coseno entre `query_vec` y sus fragmentos. Los filtros `clasificacion`, `fuente`, `fecha_desde`, `fecha_hasta` y `tipo_caso` SHALL aplicarse sobre la nota con la misma semántica que antes. Cuando hay al menos `top_k` notas que cumplen los filtros y tienen fragmentos, SHALL devolver exactamente `top_k`.

Con `settings.FRAGMENTOS_ACTIVOS == False` SHALL conservar el comportamiento anterior sobre `noticias.embedding`.

#### Scenario: Cada nota aparece una sola vez
- **WHEN** los 5 fragmentos más cercanos a la consulta pertenecen a la misma nota y hay otras 20 notas indexadas
- **AND** se llama `buscar_por_similitud(vec, top_k=5)`
- **THEN** el resultado tiene 5 notas distintas

#### Scenario: Distancia del mejor fragmento
- **WHEN** una nota tiene fragmentos a distancia 0,30, 0,12 y 0,45 de la consulta
- **THEN** la nota se devuelve con distancia 0,12

#### Scenario: Coincidencia en el final de una nota larga
- **WHEN** el contenido que responde la consulta está solo en el último fragmento de una nota de 2.000 tokens
- **THEN** la nota aparece en el resultado con la distancia de ese fragmento

#### Scenario: Filtro selectivo devuelve top_k completo
- **WHEN** solo 8 de 2.000 notas indexadas cumplen `filtros={"fuente": "pregon", "fecha_desde": date(2026, 1, 1)}`
- **AND** se llama con `top_k=5`
- **THEN** el resultado tiene 5 notas, todas de `pregon` y con fecha desde 2026-01-01

#### Scenario: Menos notas que top_k
- **WHEN** solo 3 notas cumplen los filtros
- **THEN** el resultado tiene 3 notas

#### Scenario: Flag desactivado conserva el índice anterior
- **WHEN** `settings.FRAGMENTOS_ACTIVOS == False`
- **THEN** la búsqueda usa `noticias.embedding` y no consulta `noticia_fragmentos`
