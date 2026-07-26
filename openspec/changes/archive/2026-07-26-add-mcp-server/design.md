## Context

F5 cerró con un `Retriever` que toma `(query: str, filtros: RAGFilters | None) -> RetrievalResult` y un `NoticiaRepository` con métodos para búsqueda lexical, filtros por fuente/departamento/fecha y conteo. Esos contratos son la dependencia directa de F6. La capa MCP es deliberadamente fina: toma esos contratos y los expone vía un app FastMCP sobre HTTP Streamable.

HTTP Streamable es el transport oficial de MCP a partir de la revisión de 2025 (reemplazo del antiguo SSE + endpoint dual). Usa un único endpoint HTTP que soporta tanto JSON-RPC single-shot como streaming server-to-client por chunks dentro de la misma conexión. FastMCP lo expone con `mcp.streamable_http_app()` para servirlo vía ASGI/uvicorn.

## Goals / Non-Goals

**Goals:**
- App FastMCP que exponga las 5 tools sobre HTTP Streamable, integrable con Claude Desktop y OpenCode apuntando a `http://localhost:8001/mcp/`
- Lifespan que carga el embedder una sola vez al arrancar
- Pydantic schemas que serialicen consistentemente y siempre incluyan `url` + `fuente` para citation
- Tests unitarios con el `Client` in-process de FastMCP (no requiere levantar HTTP)
- Service de docker-compose con healthcheck que arranque end-to-end con `docker compose up`
- Subcomando CLI `mcp-serve` para coherencia con `scrape`, `embed`, `search`

**Non-Goals:**
- Autenticación o rate limiting (demo local; HTTP Streamable bind a `0.0.0.0` es decisión consciente del operador)
- MCP Resources (`@mcp.resource()`) y MCP Prompts (`@mcp.prompt()`) — quedan como extensión futura mencionada en el informe
- Multi-turn / memoria conversacional — responsabilidad del cliente
- Re-ranking, cross-encoder, LLM local — F5 ya declaró retrieval-only como decisión
- Auto-detección de filtros desde el query (el agente cliente pasa filtros explícitos)
- Streaming token-by-token de respuestas — los tool results de MCP son JSON completos; el "streaming" del transport es del protocolo, no de los payloads

## Decisions

### 1. HTTP Streamable como transport, no stdio

stdio es lo más simple y lo que la mayoría de demos MCP usan, pero el TF se beneficia de mostrar un servicio HTTP real que puede ser consumido remotamente (defensa académica: "el sistema es accesible desde cualquier cliente MCP por red"). FastMCP permite exponer HTTP Streamable como app ASGI (`mcp.streamable_http_app()`), por lo que el costo es marginal. La penalización ("ahora es un servicio HTTP") se asume y se documenta en `ARCHITECTURE.md`.

Alternativa descartada: stdio. Más simple pero menos demostrable como "interfaz estandarizada accesible".

### 2. Thin wrapper sobre F5, sin lógica nueva

Las 5 tools son adapters: parsean argumentos, construyen `RAGFilters` / parámetros de filtros, llaman a `Retriever` o `NoticiaRepository`, y mapean el resultado a un Pydantic model. La filosofía MCP es que las tools devuelven datos y el agente cliente sintetiza — no se duplica lógica de retrieval ni se enriquece el output con prosa.

Alternativa descartada: layered wrapper con `summary_markdown` por response. Mezcla "datos" y "presentación", gasta horas de scope sin mejorar la sustancia técnica.

### 3. `Retriever` singleton en el lifespan, `SessionLocal` por request

El embedder ocupa ~400 MB de RAM y tarda ~10s en cargar. Cargarlo por request es inviable. Se instancia una sola vez en el `@asynccontextmanager async def lifespan(app)`, se guarda en `app.state` (o equivalente en FastMCP), y todas las tools lo reusan.

La `SessionLocal` se crea por request — patrón estándar en SQLAlchemy para evitar conexiones colgadas y aislar transacciones.

### 4. `asyncio.to_thread` para wrappear el retrieve sync

`Retriever.retrieve` es síncrono porque `embedder.embed_query` corre PyTorch en CPU/GPU. Si lo llamamos directo desde un `async def` tool, bloquea el event loop de uvicorn — los demás requests se serializan. Lo wrapeamos en `await asyncio.to_thread(retriever.retrieve, query, filtros)`. `sentence-transformers` es thread-safe para inferencia.

### 5. Schemas Pydantic con jerarquía `NoticiaSnippet` → `NoticiaSnippetRanked` / `NoticiaCompleta`

`NoticiaSnippet` es la versión liviana que aparece en listas (id, titulo, fuente, fecha, url, clasificacion, snippet ≤ 500 chars). `NoticiaSnippetRanked` lo extiende con `rank` y `distancia` para respuestas de `buscar_noticias`. `NoticiaCompleta` lo extiende con el contenido completo y los JSONB (`victimas`, `agresores`, `lugares`, `departamento`) para `consultar_caso`.

Razones: (a) tres tools devuelven listas, evitar duplicación de campos; (b) los responses de listas no deben incluir el `contenido` completo (puede ser 5–10 KB por artículo × 50 = payload pesado); (c) `url` y `fuente` quedan garantizados en todos los responses para citation.

### 6. `obtener_por_id` y `agregados` como métodos del repo (no del MCP)

Toda la lógica de DB vive en `NoticiaRepository`, igual que el resto del proyecto. El MCP llama métodos del repo. Esto mantiene la testabilidad del repo independiente del transport y permite que la CLI (o cualquier consumidor futuro) reuse esos métodos.

`agregados(fecha_desde, fecha_hasta)` devuelve `{"total": int, "por_clasificacion": dict, "por_fuente": dict, "por_departamento": dict}`. Se implementa con un único query usando 4 sub-selects o CTEs — más eficiente que 4 round-trips a la DB.

### 7. Healthcheck en `GET /health`, separado del endpoint `/mcp/`

FastMCP no expone health automáticamente. Se añade una ruta HTTP custom (FastMCP permite `mcp.custom_route`) que responde 200 si el `Retriever` está inicializado (y 503 durante el lifespan startup). Lo consume el `docker-compose healthcheck`.

### 8. Manejo de errores via `ToolError` de FastMCP

`RAGFilters.__post_init__` ya levanta `ValueError` para fechas inválidas y clasificaciones desconocidas. Lo capturamos en cada tool y lo convertimos a `ToolError(<mensaje>)` — el cliente MCP recibe un JSON-RPC error estructurado con el mensaje legible. Lo mismo para "noticia no encontrada" (`consultar_caso`). Excepciones inesperadas se loguean con stack trace y se traducen a `ToolError("error interno del servidor")` para no leakear detalles.

### 9. CLI `mcp-serve` para coherencia, no como entrypoint principal

`uv run femiscraper mcp-serve --port 8001` es equivalente a `uv run uvicorn femiscraper.mcp_server.server:app`. La razón de mantenerlo en la CLI: consistencia con `scrape`, `embed`, `search` (todos accesibles vía `femiscraper <cmd>`), y permite agregar flags específicos del dominio (`--model` para override del embedder) sin pasar por env vars.

### 10. Tests con `Client` in-process de FastMCP

FastMCP expone `Client(server)` que habla el protocolo MCP contra el server en memoria, sin TCP. Cada test puede:
1. Instanciar la app con un repo fake (sqlite-in-memory o repo mockeado)
2. Abrir un `Client(app)`
3. Llamar `await client.call_tool("buscar_noticias", {...})` y verificar el response

El embedder real se reemplaza con `FakeEmbedder` que devuelve un vector determinista del tamaño correcto — los tests son rápidos (~2s suite completa). Tests de integración con el embedder real van marcados `@pytest.mark.slow` siguiendo la convención de F5 (`tests/rag/test_integration.py`).

## Risks / Trade-offs

- **HTTP bind a `0.0.0.0` sin auth**: cualquiera en la red puede invocar las tools. Mitigación: en deployment local de demo es aceptable, pero el `README` del módulo debe advertirlo explícitamente y recomendar `127.0.0.1` o reverse-proxy con auth para uso no local.
- **Carga del embedder al arrancar bloquea el server ~10s**: durante esos 10s el `/health` devuelve 503. `docker-compose healthcheck` debe tener `start_period: 30s` para no marcar el container como unhealthy prematuramente.
- **`asyncio.to_thread` no es preemptable**: requests largas (embedder + DB query) ocupan un thread del pool por su duración. uvicorn por default tiene un threadpool razonable (40 threads); con cargas mayores habría que ajustar `--limit-concurrency` o switchear a workers múltiples. Para el TF (demo single-user) no es preocupación.
- **FastMCP API puede cambiar**: el SDK MCP de Anthropic es nuevo (2024-2025). Pin a una versión concreta en `pyproject.toml` y documentar el upgrade path como riesgo conocido.
- **Healthcheck no verifica la DB**: solo verifica que el `Retriever` está cargado. Una DB caída resultaría en errores por request, no en healthcheck rojo. Decisión consciente — agregar un `SELECT 1` por healthcheck multiplicaría el load de Postgres por la frecuencia del healthcheck.

## Open Questions

- ¿El `MCP_PATH` debe ser configurable o se fija en `/mcp/`? FastMCP usa `/mcp/` por default; cambiarlo solo tiene sentido si hay un reverse-proxy externo con path-stripping. Por ahora se deja configurable via env var pero default fijo.
- ¿`buscar_texto` debería aceptar también filtros estructurados (fuente, fecha)? La versión actual del repo solo acepta `termino`. Si se necesita, se extiende en una iteración posterior — para el MVP de F6 alcanza con el comportamiento actual.
