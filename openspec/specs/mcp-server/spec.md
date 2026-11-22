# MCP Server Spec

## Purpose

Define el servidor MCP de femiscraper: transporte, tools expuestas y contratos de respuesta.

## Requirements

### Requirement: App FastMCP expone el servidor MCP sobre HTTP Streamable

El sistema SHALL exponer un servidor FastMCP en `femiscraper/mcp_server/server.py` instanciado como `mcp = FastMCP("femiscraper", streamable_http_path=settings.MCP_PATH, ...)`. El módulo SHALL exponer además `app = mcp.streamable_http_app()` como app ASGI para uvicorn. El bind SHALL leer `settings.MCP_HOST` y `settings.MCP_PORT` (defaults `0.0.0.0` y **8001** para evitar choque con el chatbot en `8000`).

El app ASGI SHALL ser importable como `femiscraper.mcp_server.server:app` para ser arrancado por uvicorn directamente o vía el subcomando CLI `mcp-serve`.

#### Scenario: app importable sin side effects
- **WHEN** se importa `femiscraper.mcp_server.server`
- **THEN** se obtiene una instancia ASGI sin iniciar el lifespan ni cargar el embedder

#### Scenario: app expone las 5 tools registradas
- **WHEN** se llama `await mcp.list_tools()`
- **THEN** la lista contiene exactamente `buscar_noticias`, `consultar_caso`, `estadisticas`, `listar_por_filtros`, `buscar_texto`

### Requirement: Lifespan inicializa Retriever singleton y SessionLocal factory

El app SHALL declarar un `@asynccontextmanager async def lifespan(server)` que en el startup construya un `Retriever` con el embedder configurado en `settings.EMBEDDING_MODEL` y lo guarde en estado del server. El lifespan SHALL guardar también una referencia a `SessionLocal` (factory de sesiones SQLAlchemy) para que cada tool abra una session corta por request.

Durante el startup el endpoint `GET /health` SHALL devolver `503` hasta que el Retriever esté listo, y `200` después.

#### Scenario: Retriever se carga una sola vez
- **WHEN** el lifespan arranca y se hacen N requests a tools
- **THEN** `build_retriever` se invoca exactamente 1 vez

#### Scenario: cada request abre y cierra su propia session
- **WHEN** se hacen 2 requests concurrentes
- **THEN** cada request tiene su propia `SessionLocal()` (verificable porque las transacciones no se mezclan)

#### Scenario: /health responde 503 durante startup
- **WHEN** el lifespan está cargando el embedder (Retriever no inicializado todavía)
- **THEN** `GET /health` retorna status 503

#### Scenario: /health responde 200 cuando Retriever está listo
- **WHEN** el lifespan terminó y `Retriever` está en el state
- **THEN** `GET /health` retorna status 200 con body `{"status": "ok"}`

### Requirement: Tool buscar_noticias expone retrieval semántico

El sistema SHALL exponer una tool `buscar_noticias` con signature:

```
buscar_noticias(
    query: str,
    top_k: int = 5,
    clasificacion: list[str] | None = None,
    fuente: list[str] | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    tipo_caso: list[str] | None = None,
) -> BusquedaResult
```

La tool SHALL validar que `top_k` esté en `[1, 100]` y SHALL construir un `RAGFilters` con los argumentos no-None, capturar `ValueError` de su validación (fechas inválidas, clasificaciones o tipos de caso desconocidos, `top_k` fuera de rango) y convertirlo a `ToolError(str(e))`. SHALL llamar a `Retriever.retrieve(query, filtros, top_k)` envuelto en `asyncio.to_thread` para no bloquear el event loop, sin modificar el estado del Retriever compartido. SHALL mapear el `RetrievalResult` a un `BusquedaResult` con `query`, `embedder_model`, `duracion_ms`, `n_resultados` y `docs: list[NoticiaSnippetRanked]`.

`tipo_caso` SHALL aceptar `femicidio`, `tentativa` y `contexto`, y SHALL devolver las noticias con esos tipos más las abstenciones de la capa 2 (`tipo_caso` NULL, `requiere_revision` true, `clasificacion = 'relevante'`). Sin `tipo_caso` la tool SHALL NOT filtrar por tipo.

#### Scenario: happy path devuelve BusquedaResult con docs ranked
- **WHEN** se invoca `buscar_noticias("femicidio en San Pedro", top_k=3)` y el repo retorna 3 docs
- **THEN** el response tiene `n_resultados == 3`, `len(docs) == 3`, `docs[0].rank == 1`, todos con `url` y `fuente` no vacíos

#### Scenario: query vacío levanta ToolError
- **WHEN** se invoca `buscar_noticias("")` o `buscar_noticias("   ")`
- **THEN** se levanta `ToolError("query no puede estar vacio")` antes de invocar al embedder

#### Scenario: fechas inválidas levantan ToolError
- **WHEN** se invoca `buscar_noticias("foo", fecha_desde="2026-05-01", fecha_hasta="2026-04-01")`
- **THEN** se levanta `ToolError` con "fecha_desde" en el mensaje

#### Scenario: clasificación inválida levanta ToolError
- **WHEN** se invoca `buscar_noticias("foo", clasificacion=["relevante", "inexistente"])`
- **THEN** se levanta `ToolError` con "clasificaciones invalidas" en el mensaje

#### Scenario: tipo de caso inválido levanta ToolError
- **WHEN** se invoca `buscar_noticias("foo", tipo_caso=["homicidio"])` o `tipo_caso=["no_aplica"]`
- **THEN** se levanta `ToolError` con "tipos de caso invalidos" en el mensaje

#### Scenario: top_k fuera de rango levanta ToolError
- **WHEN** se invoca `buscar_noticias("foo", top_k=0)` o `top_k=101`
- **THEN** se levanta `ToolError` con "top_k" en el mensaje

#### Scenario: top_k no modifica el Retriever compartido
- **WHEN** se invoca `buscar_noticias("foo", top_k=10)` con un Retriever de default 5
- **THEN** el Retriever recibe `top_k=10` en la llamada y su default sigue en 5

#### Scenario: sin matches retorna lista vacía sin error
- **WHEN** el repo retorna `[]`
- **THEN** el response tiene `n_resultados == 0` y `docs == []`

#### Scenario: filtros se propagan al Retriever
- **WHEN** se invoca `buscar_noticias("foo", fuente=["pregon"], fecha_desde="2025-01-01", tipo_caso=["femicidio", "tentativa"])`
- **THEN** `Retriever.retrieve` recibe un `RAGFilters(fuente=["pregon"], fecha_desde=date(2025,1,1), tipo_caso=["femicidio", "tentativa"])`

#### Scenario: filtro por tipo incluye las abstenciones
- **WHEN** el corpus tiene una nota `femicidio`, una `contexto` y una abstención (`tipo_caso` NULL, `requiere_revision` true) y se filtra por `tipo_caso=["femicidio"]`
- **THEN** el resultado contiene la nota `femicidio` y la abstención, no la `contexto`

### Requirement: Tool consultar_caso devuelve una noticia completa por ID

El sistema SHALL exponer `consultar_caso(id: int) -> NoticiaCompleta`. SHALL llamar a `NoticiaRepository.obtener_por_id(id)`. Si retorna `None`, SHALL levantar `ToolError(f"noticia con id={id} no existe")`. Si retorna una `Noticia`, SHALL mapearla a `NoticiaCompleta` incluyendo todos los campos de `NoticiaSnippet` (entre ellos `tipo_caso` y `requiere_revision`) más `contenido` (completo, sin truncar), `departamento`, `score_clasificacion`, `victimas`, `agresores`, `lugares`.

#### Scenario: id existente devuelve NoticiaCompleta
- **WHEN** se invoca `consultar_caso(847)` con un id que existe
- **THEN** el response incluye `id=847`, `contenido` no vacío, `url`, `fuente`, `tipo_caso`, `requiere_revision` y los JSONB de víctimas/agresores/lugares (pueden ser null)

#### Scenario: id inexistente levanta ToolError
- **WHEN** se invoca `consultar_caso(999999)`
- **THEN** se levanta `ToolError("noticia con id=999999 no existe")`

### Requirement: Tool estadisticas devuelve agregados del corpus

El sistema SHALL exponer `estadisticas(fecha_desde: date | None = None, fecha_hasta: date | None = None) -> EstadisticasOut`. SHALL llamar a `NoticiaRepository.agregados(fecha_desde, fecha_hasta)` y mapear su resultado a `EstadisticasOut` con `total: int`, `por_clasificacion: dict[str, int]`, `por_fuente: dict[str, int]`, `por_departamento: dict[str, int]`. Las claves de cada dict SHALL omitir valores donde el count es 0.

#### Scenario: sin filtros devuelve agregados del corpus completo
- **WHEN** se invoca `estadisticas()` sobre un corpus con 1558 noticias
- **THEN** `total == 1558` y los 3 dicts suman al total cada uno

#### Scenario: con rango de fechas filtra y agrega solo lo del rango
- **WHEN** se invoca `estadisticas(fecha_desde="2025-01-01", fecha_hasta="2025-12-31")`
- **THEN** `total` cuenta solo noticias en 2025 y los dicts agregan solo esas

#### Scenario: corpus vacío devuelve totales en cero
- **WHEN** la DB no tiene noticias en el rango
- **THEN** `total == 0` y los 3 dicts son `{}`

### Requirement: Tool listar_por_filtros expone búsqueda por metadatos estructurados

El sistema SHALL exponer:

```
listar_por_filtros(
    fuente: str | None = None,
    departamento: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    clasificacion: list[str] | None = None,
    tipo_caso: list[str] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ListaPaginadaResult
```

La tool SHALL validar `clasificacion` contra `CLASIFICACIONES_VALIDAS`, `tipo_caso` contra `femicidio`, `tentativa`, `contexto`, `limit` en `[1, 200]` y `offset >= 0`, levantando `ToolError` si alguno es inválido. `tipo_caso` SHALL incluir las abstenciones de la capa 2, igual que en `buscar_noticias`.

SHALL llamar a `NoticiaRepository.contar_por_filtros` con los filtros (sin `limit` ni `offset`) y a `NoticiaRepository.listar_por_filtros` con los filtros, `limit` y `offset`. El listado SHALL ordenarse por `fecha DESC, id DESC`, de modo que páginas consecutivas no repitan ni pierdan noticias.

SHALL devolver `ListaPaginadaResult(total, offset, n_resultados, hay_mas, docs)` donde `total` es la cantidad de noticias que cumplen los filtros en la base, `n_resultados == len(docs)`, `hay_mas == offset + n_resultados < total` y `docs` es una lista de `NoticiaSnippet` con `snippet` de hasta 200 caracteres.

#### Scenario: filtra por fuente
- **WHEN** se invoca `listar_por_filtros(fuente="pregon", limit=10)`
- **THEN** todas las noticias del response tienen `fuente == "pregon"` y `len(docs) <= 10`

#### Scenario: combina varios filtros
- **WHEN** se invoca `listar_por_filtros(fuente="todojujuy", clasificacion=["relevante"], tipo_caso=["femicidio"], fecha_desde="2024-01-01")`
- **THEN** todas las noticias matchean los filtros simultáneamente (o son abstenciones en revisión)

#### Scenario: total es el conteo real, no la página
- **WHEN** existen 7 matches y se pide `limit=3`
- **THEN** `len(docs) == 3`, `n_resultados == 3`, `total == 7` y `hay_mas == true`

#### Scenario: la última página indica que no hay más
- **WHEN** existen 7 matches y se pide `limit=3, offset=6`
- **THEN** `n_resultados == 1` y `hay_mas == false`

#### Scenario: la paginación no repite ni pierde noticias del mismo día
- **WHEN** existen 5 matches con la misma fecha y se piden las páginas `offset=0, 2, 4` con `limit=2`
- **THEN** las tres páginas juntas contienen las 5 noticias, sin repetidos

#### Scenario: limit u offset fuera de rango levantan ToolError
- **WHEN** se invoca con `limit=0`, `limit=201` u `offset=-1`
- **THEN** se levanta `ToolError` con "limit" u "offset" en el mensaje

#### Scenario: clasificación o tipo de caso inválidos levantan ToolError
- **WHEN** se invoca `listar_por_filtros(clasificacion=["inexistente"])` o `listar_por_filtros(tipo_caso=["no_aplica"])`
- **THEN** se levanta `ToolError` con el valor inválido y los valores válidos en el mensaje

### Requirement: Tool buscar_texto expone búsqueda lexical exacta

El sistema SHALL exponer `buscar_texto(termino: str, limit: int = 20) -> ListaResult`. SHALL validar `termino` (no vacío ni solo whitespace) levantando `ToolError("termino no puede estar vacío")` si lo es. SHALL llamar a `NoticiaRepository.buscar_texto(termino, limit=limit)` y mapear el resultado a `ListaResult` con `NoticiaSnippet` para cada doc.

#### Scenario: encuentra termino en título
- **WHEN** existe una noticia con título "Femicidio en La Quiaca" y se invoca `buscar_texto("La Quiaca")`
- **THEN** la noticia aparece en `docs`

#### Scenario: encuentra termino en contenido
- **WHEN** existe una noticia cuyo contenido menciona "Av. Belgrano" y se invoca `buscar_texto("Belgrano")`
- **THEN** la noticia aparece en `docs`

#### Scenario: termino vacío levanta ToolError
- **WHEN** se invoca `buscar_texto("")` o `buscar_texto("   ")`
- **THEN** se levanta `ToolError`

#### Scenario: limit acota el resultado
- **WHEN** el repo retorna 50 matches y se invoca con `limit=10`
- **THEN** `len(docs) == 10`

### Requirement: Pydantic schemas garantizan url y fuente en todos los responses

El sistema SHALL definir en `femiscraper/mcp_server/schemas.py`:

- `NoticiaSnippet` con campos `id: int`, `titulo: str`, `fuente: str`, `fecha: date`, `url: str`, `clasificacion: str`, `tipo_caso: str | None`, `requiere_revision: bool`, `snippet: str` (≤ 500 chars). `requiere_revision` SHALL ser `false` cuando la columna es NULL (etiquetas manuales).
- `NoticiaSnippetRanked(NoticiaSnippet)` agrega `rank: int`, `distancia: float`.
- `NoticiaCompleta(NoticiaSnippet)` agrega `contenido: str` (completo), `departamento: str | None`, `score_clasificacion: float | None`, `victimas: list[dict] | None`, `agresores: list[dict] | None`, `lugares: list[dict] | None`.
- `BusquedaResult` con `query: str`, `embedder_model: str`, `duracion_ms: int`, `n_resultados: int`, `docs: list[NoticiaSnippetRanked]`.
- `ListaResult` con `total: int`, `docs: list[NoticiaSnippet]` (lo usa `buscar_texto`; `total` es la cantidad devuelta).
- `ListaPaginadaResult` con `total: int`, `offset: int`, `n_resultados: int`, `hay_mas: bool`, `docs: list[NoticiaSnippet]` (lo usa `listar_por_filtros`; `total` es el conteo en la base).
- `EstadisticasOut` con `fecha_desde: date | None`, `fecha_hasta: date | None`, `total: int`, `por_clasificacion: dict[str, int]`, `por_fuente: dict[str, int]`, `por_departamento: dict[str, int]`.

`score_tipo_caso` SHALL NOT exponerse en ningún schema.

#### Scenario: NoticiaSnippet trunca snippet a 500 chars máximo
- **WHEN** se construye `NoticiaSnippet(..., snippet="x" * 2000, ...)`
- **THEN** el snippet final tiene exactamente 500 caracteres

#### Scenario: los docs exponen tipo_caso y requiere_revision
- **WHEN** una tool devuelve una nota con `tipo_caso="femicidio"`, `requiere_revision=true` y otra con `tipo_caso="tentativa"`, `requiere_revision=NULL`
- **THEN** los docs tienen `("femicidio", true)` y `("tentativa", false)`

#### Scenario: NoticiaSnippetRanked hereda url y fuente
- **WHEN** se inspecciona el schema
- **THEN** `NoticiaSnippetRanked` incluye `url` y `fuente` además de `rank` y `distancia`

#### Scenario: BusquedaResult serializa a JSON con todos los campos
- **WHEN** se hace `BusquedaResult(...).model_dump_json()`
- **THEN** el JSON resultante incluye query, embedder_model, duracion_ms, n_resultados y un array `docs` con objetos que tienen url y fuente

### Requirement: Errores se traducen a ToolError de FastMCP

El sistema SHALL convertir `ValueError` originados en `RAGFilters` o en validaciones de las tools a `mcp.server.fastmcp.exceptions.ToolError` con el mensaje legible original. SHALL capturar excepciones inesperadas (e.g. `SQLAlchemyError`), loguearlas con stack trace via `loguru`, y SHALL traducirlas a `ToolError("error interno del servidor")` sin leakear detalles internos.

#### Scenario: ValueError de RAGFilters se traduce
- **WHEN** una tool construye un `RAGFilters` inválido (fechas o clasificaciones)
- **THEN** el cliente MCP recibe un JSON-RPC error con `message` igual al texto original del ValueError

#### Scenario: excepción inesperada se loguea y se traduce a mensaje genérico
- **WHEN** el repo levanta una `SQLAlchemyError` (e.g. DB caída)
- **THEN** se loguea con stack trace via loguru ERROR
- **AND** el cliente MCP recibe `ToolError("error interno del servidor")` sin detalles internos

### Requirement: Healthcheck custom route accesible fuera del protocol MCP

El sistema SHALL registrar una custom HTTP route `GET /health` (fuera del path `/mcp/`) que devuelve `{"status": "ok"}` con status 200 cuando el Retriever está inicializado, o `{"status": "starting"}` con status 503 cuando el lifespan todavía está cargando. Este endpoint NO es un tool MCP; es un endpoint HTTP plain para usar con `docker-compose healthcheck` y clientes externos.

#### Scenario: /health funciona sin sesión MCP
- **WHEN** se hace `curl http://localhost:8001/health` sin handshake MCP
- **THEN** se recibe respuesta JSON 200 o 503 según el estado del Retriever

### Requirement: Las tools describen su uso y advierten que devuelven notas, no casos

Cada tool SHALL tener una descripción (docstring, que FastMCP publica como `description`) que diga para qué sirve y para qué no. En particular:

- `buscar_noticias` SHALL definir los valores de `tipo_caso`, explicar `requiere_revision` y derivar a `listar_por_filtros` para enumerar los casos de un período.
- `listar_por_filtros` SHALL dar el ejemplo de uso para enumerar un período (`tipo_caso` + fechas + `limit=200`), explicar `total`, `hay_mas` y `offset`, advertir que `departamento` falta en la mayoría de las notas y decir que son notas, no casos, que no deben convertirse en una cantidad de femicidios.
- `estadisticas` SHALL advertir que cuenta notas, no casos, y que no responde cuántos femicidios hubo.

`estadisticas` SHALL NOT exponer agregados por `tipo_caso` hasta que exista una entidad de caso (`add-caso-entity`).

#### Scenario: toda tool tiene descripción
- **WHEN** se llama `await mcp.list_tools()`
- **THEN** las cinco tools tienen una `description` no trivial

#### Scenario: listar_por_filtros guía la enumeración
- **WHEN** se lee la descripción de `listar_por_filtros`
- **THEN** menciona `tipo_caso`, `hay_mas` y "notas, no casos"

#### Scenario: estadisticas advierte que cuenta notas
- **WHEN** se lee la descripción de `estadisticas`
- **THEN** contiene "notas, no casos"
