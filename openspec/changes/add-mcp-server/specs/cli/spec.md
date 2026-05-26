## ADDED Requirements

### Requirement: Subcomando mcp-serve arranca el server FastMCP

El sistema SHALL agregar un subcomando `mcp-serve` a la CLI `femiscraper` que arranque el app FastMCP definido en `femiscraper.mcp_server.server:app` vía uvicorn. SHALL aceptar los flags:

- `--host` (default: `settings.MCP_HOST`)
- `--port` (default: `settings.MCP_PORT`, tipo int)
- `--model` (default: `settings.EMBEDDING_MODEL`, valida contra `_EMBEDDER_FACTORIES`)

SHALL configurar el embedder model en el entorno antes de importar la app si `--model` está presente, para que el lifespan lo lea. SHALL invocar `uvicorn.run(app, host=..., port=..., lifespan="on")` y bloquear hasta SIGINT/SIGTERM.

#### Scenario: mcp-serve --help imprime las opciones esperadas
- **WHEN** se ejecuta `femiscraper mcp-serve --help`
- **THEN** la salida menciona `--host`, `--port` y `--model`

#### Scenario: mcp-serve usa defaults de Settings si no se pasan flags
- **WHEN** se ejecuta `femiscraper mcp-serve` (con uvicorn mockeado)
- **THEN** `uvicorn.run` recibe `host=settings.MCP_HOST` y `port=settings.MCP_PORT`

#### Scenario: --model inválido falla antes de arrancar el server
- **WHEN** se ejecuta `femiscraper mcp-serve --model inexistente`
- **THEN** el proceso imprime "Modelo desconocido" en stderr y sale con código no-cero sin invocar `uvicorn.run`
