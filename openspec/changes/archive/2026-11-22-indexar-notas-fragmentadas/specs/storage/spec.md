## ADDED Requirements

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
