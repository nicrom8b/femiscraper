# Configuracion de clientes MCP

El servidor MCP de femiscraper expone HTTP Streamable en `http://localhost:8000/mcp/` y un healthcheck plain en `http://localhost:8000/health`.

## Arranque local

```bash
docker compose up -d postgres
uv run alembic upgrade head
uv run python -m femiscraper.main mcp-serve --host 127.0.0.1 --port 8000
```

## Claude Desktop

```json
{
  "mcpServers": {
    "femiscraper": {
      "type": "http",
      "url": "http://localhost:8000/mcp/"
    }
  }
}
```

## OpenCode

```json
{
  "mcp": {
    "femiscraper": {
      "type": "remote",
      "url": "http://localhost:8000/mcp/"
    }
  }
}
```

## Claude Code

```json
{
  "mcpServers": {
    "femiscraper": {
      "type": "http",
      "url": "http://localhost:8000/mcp/"
    }
  }
}
```

## Transcript esperado

Usuario: Busca noticias sobre femicidio en San Pedro 2024.

Agente: Consulta `buscar_noticias` con `query="femicidio en San Pedro 2024"` y cita los resultados con `fuente` y `url`. Ejemplo: dos noticias de `pregon` y `todojujuy`, cada una con titulo, fecha y enlace original.

Transcript real con OpenCode: ver `docs/demo-transcript-opencode.md`.
