# RAG Retrieval Spec

## Purpose

Define el `Retriever` y los filtros (`RAGFilters`) de la búsqueda semántica sobre el corpus.

## Requirements

### Requirement: Retriever orquesta la búsqueda semántica sobre el corpus
El sistema SHALL implementar `Retriever` en `femiscraper/rag/retriever.py`. La clase SHALL recibir un `Embedder`, un `NoticiaRepository` y un `top_k: int = 5` por constructor. SHALL validar que `top_k` esté en el rango `[1, MAX_TOP_K]` donde `MAX_TOP_K = 100`; si no, SHALL levantar `ValueError` con el rango válido. SHALL exponer `retrieve(query: str, filtros: RAGFilters | None = None, top_k: int | None = None) -> RetrievalResult`.

`top_k` en `retrieve` SHALL usarse solo para esa llamada (validado con el mismo rango) y SHALL NOT modificar el default del constructor: el Retriever es un singleton compartido entre requests concurrentes. Con `top_k=None` SHALL usarse el default.

`RetrievedDoc` SHALL ser un dataclass con `noticia: Noticia`, `distancia: float` y `rank: int` (1-based). `RetrievalResult` SHALL ser un dataclass con `docs: list[RetrievedDoc]`, `query: str`, `embedder_model: str`, `filtros: RAGFilters` y `duracion_ms: int`.

#### Scenario: Retriever rechaza top_k inválido en el constructor
- **WHEN** se construye `Retriever(embedder, repo, top_k=0)` o `Retriever(embedder, repo, top_k=101)`
- **THEN** el constructor lanza `ValueError` con el rango válido

#### Scenario: retrieve usa top_k por llamada sin cambiar el default
- **WHEN** se llama `retrieve("query", top_k=12)` sobre un Retriever con default 5 y después `retrieve("query")`
- **THEN** el repo recibe `top_k=12` en la primera llamada y `top_k=5` en la segunda

#### Scenario: retrieve rechaza top_k por llamada fuera de rango
- **WHEN** se llama `retrieve("query", top_k=101)`
- **THEN** lanza `ValueError` con el rango válido

#### Scenario: retrieve rechaza query vacío
- **WHEN** se llama `retriever.retrieve("")` o `retriever.retrieve("   ")`
- **THEN** lanza `ValueError("query no puede estar vacio")` antes de invocar al embedder

#### Scenario: retrieve devuelve top_k ordenado y rank 1-based
- **WHEN** el repo retorna 3 docs en orden de distancia creciente
- **THEN** `result.docs[0].rank == 1`, `result.docs[1].rank == 2`, `result.docs[2].rank == 3`
- **AND** `result.docs[0].distancia <= result.docs[1].distancia`

#### Scenario: retrieve propaga RAGFilters al repo
- **WHEN** se llama `retrieve("query", filtros=RAGFilters(fuente=["todojujuy"], fecha_desde=date(2025, 1, 1)))`
- **THEN** `repo.buscar_por_similitud` recibe `filtros={"fuente": ["todojujuy"], "fecha_desde": date(2025, 1, 1)}`

#### Scenario: retrieve pasa filtros=None cuando RAGFilters es vacío
- **WHEN** se llama `retrieve("query")` sin filtros
- **THEN** `repo.buscar_por_similitud` recibe `filtros=None`

#### Scenario: retrieve devuelve lista vacía si no hay matches
- **WHEN** el repo retorna una lista vacía
- **THEN** `result.docs == []` y no se lanza excepción

#### Scenario: RetrievalResult incluye metadata completa
- **WHEN** se ejecuta `retrieve("hola")` con embedder de `name="e5-base"`
- **THEN** `result.query == "hola"`, `result.embedder_model == "e5-base"`, `result.duracion_ms >= 0`

### Requirement: RAGFilters valida invariantes en construcción
El sistema SHALL implementar `RAGFilters` como dataclass frozen en `femiscraper/rag/filters.py`. SHALL aceptar `clasificacion: Sequence[str] | None`, `fuente: Sequence[str] | None`, `fecha_desde: date | None`, `fecha_hasta: date | None`, `tipo_caso: Sequence[str] | None`. SHALL exponer `to_repo_dict() -> dict` que retorna sólo los campos no-None.

`CLASIFICACIONES_VALIDAS` SHALL ser `frozenset({"relevante", "irrelevante", "sin_clasificar"})`. `TIPOS_CASO_VALIDOS` SHALL ser `frozenset({"femicidio", "tentativa", "contexto"})`; `no_aplica` queda fuera porque es el rechazo de la capa 2.

`NoticiaRepository.buscar_por_similitud` SHALL aplicar `filtros["tipo_caso"]` como `tipo_caso IN (...)` más las abstenciones (`tipo_caso` NULL, `requiere_revision` true, `clasificacion = 'relevante'`).

#### Scenario: fecha_desde mayor que fecha_hasta lanza error
- **WHEN** se construye `RAGFilters(fecha_desde=date(2026, 5, 1), fecha_hasta=date(2026, 4, 1))`
- **THEN** lanza `ValueError` con "fecha_desde" en el mensaje

#### Scenario: clasificacion con valor inválido lanza error
- **WHEN** se construye `RAGFilters(clasificacion=["relevante", "foo"])`
- **THEN** lanza `ValueError` con "clasificaciones invalidas" en el mensaje

#### Scenario: tipo_caso con valor inválido lanza error
- **WHEN** se construye `RAGFilters(tipo_caso=["femicidio", "no_aplica"])`
- **THEN** lanza `ValueError` con "tipos de caso invalidos" en el mensaje

#### Scenario: to_repo_dict omite claves None
- **WHEN** `RAGFilters(fuente=["todojujuy"], fecha_desde=date(2025, 1, 1)).to_repo_dict()`
- **THEN** retorna `{"fuente": ["todojujuy"], "fecha_desde": date(2025, 1, 1)}`

#### Scenario: to_repo_dict incluye tipo_caso
- **WHEN** `RAGFilters(tipo_caso=["femicidio", "tentativa"]).to_repo_dict()`
- **THEN** retorna `{"tipo_caso": ["femicidio", "tentativa"]}`

#### Scenario: to_repo_dict retorna dict vacío cuando todo es None
- **WHEN** `RAGFilters().to_repo_dict()`
- **THEN** retorna `{}`

#### Scenario: RAGFilters es inmutable
- **WHEN** se intenta asignar `f.fuente = ["pregon"]` sobre una instancia existente
- **THEN** lanza excepción (frozen dataclass)

### Requirement: Retriever loguea metadata de cada query sin exponer payloads sensibles
El sistema SHALL emitir un log de nivel `INFO` por cada invocación de `retrieve` con los campos `query`, `top_k`, `filtros` (el dict serializado por `RAGFilters.to_repo_dict()` o `None`), `duracion_ms` y `n_docs` (= `len(result.docs)`). SHALL emitir adicionalmente un log de nivel `DEBUG` con los `id`s y distancias del top-k cuando el logger esté habilitado en ese nivel. SHALL NUNCA loguear el vector de embedding completo ni el campo `contenido` de las noticias.

El logger SHALL ser `logging.getLogger("femiscraper.rag.retriever")` (el módulo del `Retriever`).

#### Scenario: log INFO contiene metadata mínima por query
- **WHEN** se ejecuta `retriever.retrieve("femicidio", filtros=RAGFilters(fuente=["todojujuy"]))` con el logger en nivel `INFO`
- **THEN** se emite un record `INFO` cuyo mensaje formateado contiene `query`, `top_k`, `duracion_ms`, `n_docs` y el dict de filtros con `fuente=['todojujuy']`

#### Scenario: log DEBUG incluye ids y distancias del top-k
- **WHEN** se ejecuta `retriever.retrieve("x")` con el logger en nivel `DEBUG` y el repo devuelve 2 docs
- **THEN** se emite un record `DEBUG` cuyo mensaje formateado contiene los `id`s y distancias de esos 2 docs

#### Scenario: los logs no exponen el embedding ni el contenido del doc
- **WHEN** se ejecuta `retriever.retrieve("x")` con el logger en nivel `DEBUG`
- **THEN** ningún record emitido contiene el vector de embedding ni el atributo `contenido` de las noticias retornadas
