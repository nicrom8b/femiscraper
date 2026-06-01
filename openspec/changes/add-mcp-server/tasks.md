## 1. Skeleton y dependencias

- [x] 1.1 Crear `femiscraper/mcp_server/__init__.py`, `femiscraper/mcp_server/server.py`, `femiscraper/mcp_server/schemas.py`, `femiscraper/mcp_server/deps.py` (vacíos)
- [x] 1.2 Crear `tests/mcp_server/__init__.py`, `tests/mcp_server/conftest.py` (esqueleto vacío)
- [x] 1.3 Agregar deps: `uv add "mcp[cli]" uvicorn`
- [x] 1.4 Verificar import: `uv run python -c "from mcp.server.fastmcp import FastMCP; print(FastMCP)"`
- [x] 1.5 Agregar `MCP_HOST`, `MCP_PORT`, `MCP_PATH` a `femiscraper/config.py` con defaults `0.0.0.0` / `8000` / `/mcp`
- [x] 1.6 Test rápido: `uv run python -c "from femiscraper.config import settings; print(settings.MCP_HOST, settings.MCP_PORT, settings.MCP_PATH)"`

## 2. Pydantic response schemas

- [x] 2.1 Crear `tests/mcp_server/test_schemas.py` con tests de serialización (5 tests: `NoticiaSnippet`, `NoticiaSnippetRanked` hereda y agrega rank+distancia, `NoticiaCompleta` hereda y agrega contenido+JSONB, `BusquedaResult` agrega query+embedder_model+duracion_ms+n_resultados, `EstadisticasOut` con dicts vacíos)
- [x] 2.2 Correr tests — deben fallar por `ModuleNotFoundError`
- [x] 2.3 Implementar `femiscraper/mcp_server/schemas.py` con `NoticiaSnippet`, `NoticiaSnippetRanked(NoticiaSnippet)`, `NoticiaCompleta(NoticiaSnippet)`, `BusquedaResult`, `ListaResult`, `EstadisticasOut`
- [x] 2.4 Correr tests — 5 passed
- [x] 2.5 `uv run ruff check femiscraper/mcp_server/schemas.py tests/mcp_server/test_schemas.py` — sin errores

## 3. NoticiaRepository.obtener_por_id

- [x] 3.1 Agregar 2 tests en `tests/storage/test_repository.py`: `test_obtener_por_id_existente` y `test_obtener_por_id_inexistente`
- [x] 3.2 Correr tests nuevos — deben fallar
- [x] 3.3 Implementar `obtener_por_id(id: int) -> Noticia | None` en `femiscraper/storage/repository.py` con `self._session.get(Noticia, id)`
- [x] 3.4 Correr tests — 2 passed
- [x] 3.5 `uv run ruff check femiscraper/storage/repository.py tests/storage/test_repository.py` — sin errores

## 4. NoticiaRepository.agregados

- [x] 4.1 Agregar 4 tests en `tests/storage/test_repository.py`: `test_agregados_sin_rango`, `test_agregados_con_fecha_desde`, `test_agregados_con_rango_completo`, `test_agregados_corpus_vacio`
- [x] 4.2 Correr tests — deben fallar
- [x] 4.3 Implementar `agregados(fecha_desde: date | None, fecha_hasta: date | None) -> dict` con 4 GROUP BY queries (clasificacion, fuente, departamento) + count(*) total
- [x] 4.4 Correr tests — 4 passed
- [x] 4.5 `uv run ruff check` — sin errores

## 5. Lifespan + Retriever singleton + healthcheck

- [x] 5.1 Crear `tests/mcp_server/test_lifespan.py` con 3 tests: `test_lifespan_inicializa_retriever`, `test_health_endpoint_ok`, `test_health_endpoint_503_durante_startup` (con FakeEmbedder lento)
- [x] 5.2 Correr tests — deben fallar
- [x] 5.3 Implementar `femiscraper/mcp_server/deps.py` con `build_retriever()` factory (reusa `_EMBEDDER_FACTORIES` de `main.py` — extraer a un módulo compartido si hace falta) y `get_session_factory()`
- [x] 5.4 Implementar `femiscraper/mcp_server/server.py` con `mcp = FastMCP("femiscraper", ...)`, `app = mcp.streamable_http_app()`, lifespan que crea `Retriever` y lo guarda en state, custom route `GET /health` que devuelve 200 si retriever listo / 503 si no
- [x] 5.5 Correr tests — 3 passed
- [x] 5.6 `uv run ruff check femiscraper/mcp_server/ tests/mcp_server/` — sin errores

## 6. Tool `buscar_noticias`

- [x] 6.1 Crear `tests/mcp_server/test_buscar_noticias.py` con 6 tests: happy path con FakeEmbedder, top_k=10, sin resultados (DB vacía), filtros propagados al Retriever, `fecha_desde > fecha_hasta` retorna ToolError, `query=""` retorna ToolError
- [x] 6.2 Correr tests — fallan (tool no existe)
- [x] 6.3 Implementar `@mcp.tool() async def buscar_noticias(...)` en `server.py` usando `asyncio.to_thread(retriever.retrieve, ...)` y mapeo a `BusquedaResult`
- [x] 6.4 Catch `ValueError` (de `RAGFilters` o `retrieve` query vacío) → `raise ToolError(str(e))`
- [x] 6.5 Correr tests — 6 passed

## 7. Tool `consultar_caso`

- [x] 7.1 Crear `tests/mcp_server/test_consultar_caso.py` con 3 tests: id existente devuelve `NoticiaCompleta`, id inexistente lanza ToolError, mapeo correcto de JSONB (victimas/agresores/lugares)
- [x] 7.2 Correr tests — fallan
- [x] 7.3 Implementar `@mcp.tool() async def consultar_caso(id: int)` que abre session, llama `repo.obtener_por_id`, mapea a `NoticiaCompleta` o levanta ToolError
- [x] 7.4 Correr tests — 3 passed

## 8. Tool `estadisticas`

- [x] 8.1 Crear `tests/mcp_server/test_estadisticas.py` con 4 tests: sin filtros agrega todo el corpus, con `fecha_desde`, con rango completo, corpus vacío devuelve `total=0` y dicts vacíos
- [x] 8.2 Correr tests — fallan
- [x] 8.3 Implementar `@mcp.tool() async def estadisticas(fecha_desde, fecha_hasta)` que llama `repo.agregados` y mapea a `EstadisticasOut`
- [x] 8.4 Correr tests — 4 passed

## 9. NoticiaRepository.listar_por_filtros (método nuevo)

- [x] 9.1 Agregar 4 tests en `tests/storage/test_repository.py`: filtro por fuente, combinado fuente+clasificacion+fecha, limit aplicado, orden por fecha DESC
- [x] 9.2 Correr tests — fallan
- [x] 9.3 Implementar `listar_por_filtros` en `NoticiaRepository` con query compuesto que combina filtros no-None con AND, `order_by(Noticia.fecha.desc())` y `.limit(limit)`
- [x] 9.4 Correr tests — 4 passed

## 10. NoticiaRepository.buscar_texto extendido con limit

- [x] 10.1 Agregar 2 tests en `tests/storage/test_repository.py`: sin limit devuelve todos los matches (backwards-compat), con limit acota el resultado
- [x] 10.2 Correr tests — el segundo falla
- [x] 10.3 Modificar `buscar_texto(termino, limit=None)` para aplicar `.limit(limit)` cuando no es None
- [x] 10.4 Correr tests — 2 passed
- [x] 10.5 Verificar callers existentes no rotos: `uv run pytest tests/storage/ -v` — todos passed

## 11. Tool `listar_por_filtros`

- [x] 11.1 Crear `tests/mcp_server/test_listar_por_filtros.py` con 5 tests: filtro por fuente, por departamento, por rango fechas, combinado, clasificación inválida levanta ToolError
- [x] 11.2 Correr tests — fallan
- [x] 11.3 Implementar `@mcp.tool() async def listar_por_filtros(...)` que valida `clasificacion` y llama `repo.listar_por_filtros`
- [x] 11.4 Correr tests — 5 passed

## 12. Tool `buscar_texto`

- [x] 12.1 Crear `tests/mcp_server/test_buscar_texto.py` con 3 tests: termino encuentra en título, encuentra en contenido, termino vacío levanta ToolError
- [x] 12.2 Correr tests — fallan
- [x] 12.3 Implementar `@mcp.tool() async def buscar_texto(termino, limit)` que llama `repo.buscar_texto(termino, limit=limit)`
- [x] 12.4 Correr tests — 3 passed

## 13. CLI mcp-serve

- [x] 13.1 Crear `tests/test_cli_mcp_serve.py` con 2 tests: `--help` imprime opciones, flags `--host --port --model` se pasan correctamente a uvicorn (mock de `uvicorn.run`)
- [x] 13.2 Correr tests — fallan
- [x] 13.3 Implementar `cmd_mcp_serve` en `femiscraper/main.py` que importa `app` de `mcp_server.server` y lo arranca con `uvicorn.run(app, host=..., port=...)`
- [x] 13.4 Agregar subparser `mcp-serve` con flags `--host`, `--port`, `--model`
- [x] 13.5 Correr tests — 2 passed
- [x] 13.6 Smoke test manual: `uv run python -m femiscraper.main mcp-serve --help`

## 14. Docker Compose service

- [x] 14.1 Agregar servicio `femiscraper-mcp` en `docker-compose.yml`: build del Dockerfile actual, command `uv run python -m femiscraper.main mcp-serve --host 0.0.0.0 --port 8000`, depends_on postgres healthy, healthcheck `curl -f http://localhost:8000/health` con `start_period: 30s`, ports `8000:8000`, env vars `DB_URL`, `EMBEDDING_MODEL`, `MCP_HOST`, `MCP_PORT`
- [x] 14.2 Verificar build: `docker compose build femiscraper-mcp`
- [x] 14.3 Smoke test E2E: `docker compose up -d postgres && docker compose up femiscraper-mcp` — el container queda healthy
- [x] 14.4 Verificar `/health`: `curl http://localhost:8000/health` — 200 OK
- [x] 14.5 Verificar `/mcp`: inicializar sesión MCP HTTP Streamable y llamar `tools/list` con `Mcp-Session-Id` — lista las 5 tools

## 15. Documentación

- [x] 15.1 Crear `docs/mcp-client-config.md` con: snippet de config para Claude Desktop, snippet para OpenCode, snippet para Claude Code, ejemplo de transcript completo (1 query + 1 respuesta del agente citando 2 noticias)
- [x] 15.2 Actualizar `ARCHITECTURE.md`: agregar sección "MCP Server" describiendo HTTP Streamable, las 5 tools, el flujo de request, lifespan, deployment con docker-compose. Modificar la línea "No es un servicio HTTP" — ahora sí lo es (opcionalmente).
- [x] 15.3 Crear README en `femiscraper/mcp_server/README.md` con quickstart de 5 líneas (arrancar, healthcheck, ejemplo de call_tool)
- [x] 15.4 Actualizar el README principal del proyecto: mencionar el servicio MCP en la sección de uso

## 16. Verificación final de la suite

- [x] 16.1 `uv run pytest -v -m "not slow"` — todos passed (esperado: ~225 tests, incluyendo ~25 nuevos del módulo mcp_server)
- [x] 16.2 `uv run ruff check femiscraper/ tests/` — sin errores
- [ ] 16.3 `uv run alembic check` — bloqueado por drift preexistente de índice HNSW `idx_noticias_embedding_hnsw` (este change no toca schema)
- [x] 16.4 Smoke test integrado: `docker compose up -d postgres && docker compose up -d femiscraper-mcp` → `curl http://localhost:8000/health` → 200

## 17. Milestone — Demo end-to-end con clientes MCP (manual)

- [ ] 17.1 Configurar Claude Desktop con `claude_desktop_config.json` apuntando a `http://localhost:8000/mcp/`
- [x] 17.2 Configurar OpenCode con el servidor MCP `femiscraper` apuntando a `http://localhost:8000/mcp/`
- [ ] 17.3 Verificar en ambos clientes que aparecen las 5 tools de `femiscraper`
- [ ] 17.4 Hacer 3 queries de prueba en Claude Desktop: una de búsqueda semántica ("femicidio en San Pedro 2024"), una de estadísticas ("cuántos femicidios hubo en marzo"), una mixta ("dame las 3 noticias más recientes de Pregón sobre tentativas")
- [x] 17.5 Repetir las 3 queries de prueba en OpenCode para validar interoperabilidad del mismo server MCP
- [ ] 17.6 Capturar transcripts y guardarlos en `docs/demo-transcript-claude-desktop.md` y `docs/demo-transcript-opencode.md`

## 18. Milestone — Cierre en vault Obsidian (manual)

- [ ] 18.1 Actualizar frontmatter de F6 en el vault: `estado: completada`, `horas_reales: <total>`
- [ ] 18.2 Marcar las tareas a/b/c de `F6 - Servidor MCP.md` como completadas
- [ ] 18.3 Actualizar la tabla de "Fases del proyecto" en `Trabajo Final - RAG MCP Femicidios Jujuy.md`: F6 ✅
