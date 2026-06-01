## Why

F5 dejó al `Retriever` y al `NoticiaRepository` como interfaces estables consumibles desde Python, pero el objetivo del TF (`Trabajo Final — RAG MCP Femicidios Jujuy`) requiere exponer esas capacidades a través del protocolo MCP estandarizado para que cualquier agente cliente (Claude Desktop, OpenCode, Claude Code, scripts ad-hoc) pueda usarlas sin acoplarse al código del proyecto. Sin F6 el corpus es consumible solo via CLI o Python — la promesa académica de "interfaz MCP estandarizada" queda incumplida.

## What Changes

- Nuevo paquete `femiscraper/mcp_server/` con un app FastMCP que expone 5 tools sobre HTTP Streamable:
  - `buscar_noticias(query, top_k, clasificacion, fuente, fecha_desde, fecha_hasta) -> BusquedaResult` (wrap del `Retriever`)
  - `consultar_caso(id) -> NoticiaCompleta` (fetch por ID)
  - `estadisticas(fecha_desde, fecha_hasta) -> EstadisticasOut` (agregados por clasificación / fuente / departamento)
  - `listar_por_filtros(fuente, departamento, fecha_desde, fecha_hasta, clasificacion, limit) -> ListaResult` (filtros estructurados sin semántica)
  - `buscar_texto(termino, limit) -> ListaResult` (búsqueda lexical exacta sobre título y contenido)
- Pydantic response models en `femiscraper/mcp_server/schemas.py`: `NoticiaSnippet`, `NoticiaSnippetRanked`, `NoticiaCompleta`, `BusquedaResult`, `ListaResult`, `EstadisticasOut`. Todas incluyen `url` y `fuente` para citation.
- Lifespan que instancia un `Retriever` singleton al arrancar (carga del embedder ~10s) y un `SessionLocal` factory por request.
- Endpoint adicional `GET /health` para `docker-compose healthcheck` y verificación de liveness por clientes.
- Nuevo subcomando CLI `femiscraper mcp-serve --host --port --model` que arranca el server vía uvicorn.
- Métodos nuevos en `NoticiaRepository`: `obtener_por_id(id) -> Noticia | None`, `agregados(fecha_desde, fecha_hasta) -> dict` (4 GROUP BY combinados), y `listar_por_filtros(fuente, departamento, fecha_desde, fecha_hasta, clasificacion, limit) -> list[Noticia]`.
- Extensión backwards-compatible de `NoticiaRepository.buscar_texto` para aceptar `limit: int | None = None`.
- Nuevas variables en `Settings`: `MCP_HOST`, `MCP_PORT`, `MCP_PATH`.
- Nuevas dependencias: `mcp[cli]` (incluye FastMCP), `uvicorn`.
- Nuevo servicio `femiscraper-mcp` en `docker-compose.yml` que comparte la DB de Postgres existente.
- Documentación: `docs/mcp-client-config.md` (config para Claude Desktop, OpenCode y Claude Code + transcripts de demo), update de `ARCHITECTURE.md` (ya no es solo batch — hay un servicio HTTP long-running).

## Capabilities

### New Capabilities

- `mcp-server`: aplicación FastMCP con HTTP Streamable transport, lifespan management del Retriever, 5 tools que exponen retrieval semántico, fetch por ID, agregados estadísticos, filtros estructurados y búsqueda lexical. Contrato público para agentes MCP cliente.

### Modified Capabilities

- `cli`: agrega subcomando `mcp-serve` con flags `--host`, `--port`, `--model`.
- `storage`: agrega `obtener_por_id`, `agregados`, `listar_por_filtros`. Extiende `buscar_texto` para aceptar `limit`.

## Impact

- **Código nuevo**: `femiscraper/mcp_server/` (~250 líneas), `tests/mcp_server/` (~300 líneas), `docs/mcp-client-config.md`
- **Modificado**: `femiscraper/main.py` (subcomando `mcp-serve`), `femiscraper/storage/repository.py` (2 métodos nuevos), `femiscraper/config.py` (3 settings), `pyproject.toml` (deps), `docker-compose.yml` (servicio nuevo), `ARCHITECTURE.md`
- **Sin migraciones Alembic** — no hay cambios de schema
- **F7 (evaluación)** queda desbloqueada: ya hay un endpoint MCP testeable end-to-end
- **Riesgo de rotura**: ninguno en los flujos existentes. El nuevo servicio es opt-in.
