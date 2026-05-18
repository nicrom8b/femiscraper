## ADDED Requirements

### Requirement: Tabla `noticias` expone columnas de embedding (pgvector)
La tabla `noticias` SHALL incluir las columnas:
- `embedding vector(N)` (NULLABLE, default NULL) — vector denso del contenido, donde N es la dimensión configurada en `settings.EMBEDDING_DIM`.
- `embedding_model VARCHAR(100)` (NULLABLE, default NULL) — identificador del modelo que generó el embedding (auditoría).
- `embedding_at TIMESTAMPTZ` (NULLABLE, default NULL) — timestamp de generación del embedding (auditoría).

La tabla `noticias` SHALL NO incluir las columnas `chroma_id` ni `embeddings_ok`. Estas SHALL ser eliminadas en la migración `0002_pgvector.py` con sus correspondientes `op.drop_column` y restauradas en el `downgrade()`.

#### Scenario: Schema post-migración tiene las columnas pgvector
- **WHEN** se aplica `alembic upgrade head` sobre una BD que tiene `0001_initial` aplicada
- **THEN** la tabla `noticias` contiene las columnas `embedding`, `embedding_model`, `embedding_at`
- **AND** NO contiene `chroma_id` ni `embeddings_ok`
- **AND** la extensión `vector` está instalada en la BD

#### Scenario: Downgrade restaura el schema previo
- **WHEN** se aplica `alembic downgrade -1` sobre una BD con `0002_pgvector` aplicada
- **THEN** la tabla `noticias` recupera `chroma_id` (VARCHAR(100), nullable) y `embeddings_ok` (BOOLEAN, NOT NULL default false)
- **AND** NO contiene `embedding`, `embedding_model`, `embedding_at`

#### Scenario: Una noticia recién insertada tiene embedding NULL
- **WHEN** se persiste una `Noticia` por primera vez vía `repository.guardar()`
- **THEN** `noticia.embedding IS NULL`
- **AND** `noticia.embedding_model IS NULL`
- **AND** `noticia.embedding_at IS NULL`

### Requirement: NoticiaRepository expone iterador de noticias pendientes de embedding
`NoticiaRepository` SHALL exponer un método `pendientes_de_embedding(include_unclassified: bool = False) -> Iterator[Noticia]` que rinda noticias con `embedding IS NULL`, filtradas por clasificación:
- Default (`include_unclassified=False`): `clasificacion IN ('femicidio', 'tentativa')`.
- Con `include_unclassified=True`: agrega también `clasificacion = 'sin_clasificar'`. Las noticias con `clasificacion = 'irrelevante'` SHALL NO retornarse en ningún caso.

El resultado SHALL ordenarse por `fecha DESC` para procesar lo más reciente primero.

#### Scenario: Filtro default excluye irrelevantes y sin_clasificar
- **WHEN** la BD tiene 100 noticias `clasificacion='femicidio'` sin embedding, 50 `irrelevante` sin embedding, 20 `sin_clasificar` sin embedding
- **AND** se itera `repo.pendientes_de_embedding()`
- **THEN** se reciben exactamente 100 noticias y todas tienen `clasificacion='femicidio'`

#### Scenario: include_unclassified agrega sin_clasificar
- **WHEN** el mismo escenario anterior
- **AND** se itera `repo.pendientes_de_embedding(include_unclassified=True)`
- **THEN** se reciben 120 noticias (100 femicidio + 20 sin_clasificar; las 50 irrelevantes siguen excluidas)

#### Scenario: Solo retorna las pendientes
- **WHEN** la BD tiene 100 noticias `femicidio`, de las cuales 30 ya tienen `embedding IS NOT NULL`
- **AND** se itera `repo.pendientes_de_embedding()`
- **THEN** se reciben exactamente 70 noticias y todas tienen `embedding IS NULL`

#### Scenario: Orden cronológico descendente
- **WHEN** se itera `repo.pendientes_de_embedding()` sobre una BD con noticias de varias fechas
- **THEN** las noticias se entregan en orden `fecha DESC` (más reciente primero)

### Requirement: NoticiaRepository persiste embedding con auditoría
`NoticiaRepository` SHALL exponer un método `guardar_embedding(id: int, vector: list[float], model: str) -> None` que actualice los campos `embedding`, `embedding_model` y `embedding_at` en una sola transacción.

#### Scenario: Persiste vector + modelo + timestamp
- **WHEN** se llama `repo.guardar_embedding(noticia.id, [0.1, 0.2, ...], "intfloat/multilingual-e5-base")`
- **THEN** la fila de `noticia` queda con `embedding` igual al vector pasado
- **AND** `embedding_model = "intfloat/multilingual-e5-base"`
- **AND** `embedding_at` es un timestamp posterior al inicio de la llamada

#### Scenario: Sobrescribe embedding existente
- **WHEN** una noticia ya tiene `embedding`, `embedding_model="modelo_A"`, `embedding_at=T1` poblados
- **AND** se llama `repo.guardar_embedding(noticia.id, nuevo_vector, "modelo_B")`
- **THEN** la fila queda con `embedding=nuevo_vector`, `embedding_model="modelo_B"`, `embedding_at > T1`

#### Scenario: Falla si la dim no coincide
- **WHEN** se llama `repo.guardar_embedding(id, vector, model)` con un vector cuya longitud difiere de `settings.EMBEDDING_DIM`
- **THEN** la operación falla con error claro indicando el mismatch de dimensiones
- **AND** la fila no se modifica

### Requirement: NoticiaRepository busca por similitud coseno con filtros opcionales
`NoticiaRepository` SHALL exponer un método `buscar_por_similitud(query_vec: list[float], top_k: int = 5, filtros: dict | None = None) -> list[tuple[Noticia, float]]` que retorne los top-k vecinos por distancia coseno ascendente, con filtros opcionales aplicados como condiciones AND en la query SQL.

Cuando `filtros` es None o `{}`, no se aplican condiciones extra. Las claves soportadas en `filtros` SHALL incluir como mínimo:
- `clasificacion: str` — `WHERE clasificacion = <valor>`
- `fuente: str` — `WHERE fuente = <valor>`
- `fecha_desde: date` — `WHERE fecha >= <valor>`
- `fecha_hasta: date` — `WHERE fecha <= <valor>`

Las noticias con `embedding IS NULL` SHALL ser excluidas del resultado.

#### Scenario: Retorna top-k ordenado por distancia
- **WHEN** la BD tiene 100 noticias con embedding
- **AND** se llama `repo.buscar_por_similitud(query_vec, top_k=5)`
- **THEN** se retornan exactamente 5 tuplas `(Noticia, distancia)`
- **AND** las distancias están en orden ascendente

#### Scenario: Top-k respeta el filtro de clasificación
- **WHEN** la BD tiene noticias con clasificación mixta y todas con embedding
- **AND** se llama `repo.buscar_por_similitud(query_vec, top_k=5, filtros={"clasificacion": "femicidio"})`
- **THEN** todas las noticias retornadas tienen `clasificacion='femicidio'`

#### Scenario: Top-k respeta filtros de rango de fecha
- **WHEN** se llama `repo.buscar_por_similitud(query_vec, top_k=10, filtros={"fecha_desde": date(2025,6,1), "fecha_hasta": date(2025,12,31)})`
- **THEN** todas las noticias retornadas tienen `fecha` dentro del rango cerrado `[2025-06-01, 2025-12-31]`

#### Scenario: Noticias sin embedding no aparecen
- **WHEN** la BD tiene 30 noticias con embedding y 70 sin embedding
- **AND** se llama `repo.buscar_por_similitud(query_vec, top_k=50)`
- **THEN** se retornan a lo sumo 30 tuplas y ninguna corresponde a una noticia con `embedding IS NULL`

#### Scenario: top_k mayor al universo retorna lo disponible
- **WHEN** la BD tiene 10 noticias con embedding
- **AND** se llama `repo.buscar_por_similitud(query_vec, top_k=50)`
- **THEN** se retornan exactamente 10 tuplas (no levanta excepción)
