## MODIFIED Requirements

### Requirement: buscar_por_similitud devuelve notas puntuadas por su mejor fragmento
`NoticiaRepository.buscar_por_similitud(query_vec, top_k, filtros)` SHALL buscar sobre `noticia_fragmentos` y devolver `list[tuple[Noticia, float]]` con a lo sumo `top_k` notas distintas, ordenadas por distancia ascendente, donde la distancia de una nota es la menor distancia coseno entre `query_vec` y sus fragmentos. Los filtros `clasificacion`, `fuente`, `fecha_desde`, `fecha_hasta` y `tipo_caso` SHALL aplicarse sobre la nota con la misma semántica que antes. Cuando hay al menos `top_k` notas que cumplen los filtros y tienen fragmentos, SHALL devolver exactamente `top_k`. No existe otro modo de búsqueda ni flag que lo seleccione.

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

#### Scenario: Nota indexada sin fragmentos no aparece
- **WHEN** una nota tiene `embedding_at` cargado pero ningún fragmento
- **THEN** `buscar_por_similitud` no la devuelve

### Requirement: quitar_del_indice elimina fragmentos y estado de indexado
`NoticiaRepository` SHALL eliminar los fragmentos de una nota y poner en `NULL` sus campos `embedding_model` y `embedding_at` en todo camino que saque la nota del índice, incluido `persistir_extraccion` cuando `tipo_caso == "no_aplica"`.

#### Scenario: no_aplica saca la nota del índice
- **WHEN** `persistir_extraccion` asigna `tipo_caso="no_aplica"` a una nota con 3 fragmentos
- **THEN** la nota queda sin fragmentos y con `embedding_at IS NULL`
- **AND** `buscar_por_similitud` deja de devolverla

## ADDED Requirements

### Requirement: La tabla noticias no guarda vectores
La tabla `noticias` SHALL NOT tener columna `embedding` ni el índice `idx_noticias_embedding_hnsw`. La migración `0011_drop_embedding_nota` SHALL eliminarlos; su `downgrade` SHALL recrear la columna (`vector(768)`, nullable) y el índice HNSW vacíos. `NoticiaRepository` SHALL NOT exponer `guardar_embedding`.

#### Scenario: Upgrade elimina columna e índice
- **WHEN** se aplica `alembic upgrade head` sobre una base en `0010`
- **THEN** `noticias` no tiene columna `embedding` ni índice `idx_noticias_embedding_hnsw`
- **AND** `noticia_fragmentos` y sus datos no cambian

#### Scenario: Downgrade recrea la estructura vacía
- **WHEN** se aplica `alembic downgrade -1` desde `0011`
- **THEN** `noticias.embedding` existe, es nullable y está en `NULL` en todas las filas
- **AND** existe `idx_noticias_embedding_hnsw`

#### Scenario: Variable vieja en el entorno no rompe el arranque
- **WHEN** el entorno define `FRAGMENTOS_ACTIVOS=true`
- **THEN** `Settings()` se construye sin error
