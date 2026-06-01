# MCP Server

```bash
docker compose up -d postgres
uv run alembic upgrade head
uv run python -m femiscraper.main mcp-serve --host 127.0.0.1 --port 8000
curl http://localhost:8000/health
curl -X POST http://localhost:8000/mcp/ -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

Use `127.0.0.1` para demos locales. `0.0.0.0` expone las tools en la red sin autenticacion.
