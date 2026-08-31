# Conexión MCP: chatbot-sv ↔ femiscraper

Requisitos y datos de conexión para que el chatbot Siempre Vivas
(`chatbot-sv.duckdns.org`, repo `~/code/chatbot`) consuma el servidor MCP de
femiscraper.

> **Estado actual (2026-08-31): integrado y en producción.** El chatbot tiene
> cliente MCP en `my_agent/mcp_client.py` (`build_femiscraper_client()`), lo
> registra como ToolProvider del agente Strands en `my_agent/agent.py` con
> prefijo `femiscraper_`, y degrada graceful cuando el MCP no responde. Además
> **persiste las fuentes de femiscraper** que usó en cada respuesta
> (`_collect_femiscraper_sources`), que se muestran en el visualizador de
> conversaciones del staff.
>
> Este doc dejó de ser un contrato a futuro y pasó a ser la referencia de
> conexión de una integración que ya funciona.

Relacionado: `docs/mcp-client-config.md` (clientes genéricos: OpenCode, Claude).

---

## Endpoint femiscraper

| Campo | Valor |
|---|---|
| URL MCP | `http://localhost:8001/mcp` |
| Transport | MCP **HTTP Streamable** (no SSE puro legacy) |
| Health | `GET http://localhost:8001/health` → `{"status":"ok"}` |
| Auth | ninguna |
| Bind | `0.0.0.0:8001` |
| Puerto | **8001** (no 8000: lo usa el propio chatbot-api) |

### Arranque del servidor

```bash
cd ~/code/femiscraper
docker compose up -d postgres femiscraper-mcp
curl -sf http://localhost:8001/health
```

Alternativa host (sin Docker del MCP):

```bash
docker compose up -d postgres
uv sync --extra ml
uv run python -m femiscraper.main mcp-serve --host 0.0.0.0 --port 8001
```

---

## Tools expuestas

| Tool | Parámetros clave | Uso |
|---|---|---|
| `buscar_noticias` | `query`, `top_k`, `clasificacion`, `fuente`, `fecha_desde`, `fecha_hasta` | Búsqueda semántica (RAG + embeddings) |
| `buscar_texto` | `termino`, `limit` | Full-text sobre título/contenido |
| `consultar_caso` | `id` | Detalle completo de una noticia |
| `listar_por_filtros` | `fuente`, `departamento`, `fecha_*`, `clasificacion`, `limit` | Listado filtrado |
| `estadisticas` | `fecha_desde`, `fecha_hasta` | Agregados por fuente/clasificación |

Clasificaciones válidas (cuando existan etiquetas): ver `femiscraper/rag/filters.py`
(`CLASIFICACIONES_VALIDAS`). Hoy el corpus puede estar mayormente en
`sin_clasificar`.

---

## Red Docker: chatbot no ve `localhost` del host

El servicio `api` de chatbot corre en la red `chatbot_default`. Desde adentro,
`localhost` es el propio container, **no** el host ni femiscraper.

### Opción A — host gateway (rápida)

En `~/code/chatbot/docker-compose.yml`, service `api`:

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
environment:
  FEMISCRAPER_MCP_URL: http://host.docker.internal:8001/mcp
```

Requisito: `femiscraper-mcp` publicado en el host (`8001:8001`).

Smoke desde el container:

```bash
docker exec chatbot-api-1 curl -sf http://host.docker.internal:8001/health
```

### Opción B — red compartida (recomendada)

Unir ambos stacks a una red común (p.ej. `caddy_edge` o una `siempre_vivas_net`):

```yaml
# femiscraper/docker-compose.yml → femiscraper-mcp
networks:
  - default
  - caddy_edge   # o red dedicada external: true

# chatbot/docker-compose.yml → api
environment:
  FEMISCRAPER_MCP_URL: http://femiscraper-mcp:8001/mcp
networks:
  - default
  - caddy_edge
```

El hostname DNS es el **nombre del servicio** Compose (`femiscraper-mcp`), no el
container name con sufijo de proyecto (salvo `container_name` fijo).

---

## Config de cliente MCP (referencia)

### Variable de entorno sugerida (chatbot)

```bash
FEMISCRAPER_MCP_URL=http://host.docker.internal:8001/mcp
# o, con red compartida:
# FEMISCRAPER_MCP_URL=http://femiscraper-mcp:8001/mcp
```

### OpenCode / JSON genérico

```json
{
  "mcp": {
    "femiscraper": {
      "type": "remote",
      "url": "http://localhost:8001/mcp",
      "enabled": true
    }
  }
}
```

En el repo femiscraper ya están:

- `opencode.json` → `http://localhost:8001/mcp`
- `.mcp.json` → mismo URL

---

## Requisitos del lado chatbot (pendientes de implementar)

1. Cliente MCP HTTP Streamable (SDK oficial o HTTP manual con sesión).
2. Leer `FEMISCRAPER_MCP_URL` desde env.
3. Registrar las 5 tools en el agente Strands (o proxyar llamadas).
4. Manejar errores: servidor caído (health ≠ 200), timeout, tool error.
5. No hardcodear `:8000` (conflicto con la API propia).

### Handshake mínimo (smoke HTTP)

```bash
# 1. health
curl -sf http://localhost:8001/health

# 2. initialize (streamable)
curl -s -X POST 'http://localhost:8001/mcp' \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{
    "jsonrpc":"2.0","id":1,"method":"initialize",
    "params":{
      "protocolVersion":"2024-11-05",
      "capabilities":{},
      "clientInfo":{"name":"chatbot-sv","version":"0.1"}
    }
  }'
# → header Mcp-Session-Id + result serverInfo.name = "femiscraper"
```

Notas de protocolo:

- Path canónico **sin** trailing slash: `/mcp` (con `/mcp/` el server responde 307).
- GET a `/mcp` sin `Accept: text/event-stream` → 406.
- Tras `initialize`, enviar `notifications/initialized` y luego `tools/list` /
  `tools/call` con header `Mcp-Session-Id`.

---

## Checklist de integración

- [ ] `femiscraper-mcp` healthy en `:8001`
- [ ] Red: host-gateway **o** red compartida entre stacks
- [ ] `FEMISCRAPER_MCP_URL` en chatbot-api
- [ ] Cliente MCP en el agente
- [ ] Smoke: `estadisticas` y `buscar_texto("femicidio")` desde chatbot
- [ ] Reiniciar sesión del cliente si cambió el puerto/URL

---

## Troubleshooting

| Síntoma | Causa probable | Acción |
|---|---|---|
| SSE / HTTP 404 en `/mcp` | Cliente apunta a `:8000` (chatbot-api) | Usar `:8001` |
| Connection refused | MCP no levantado | `docker compose up -d femiscraper-mcp` |
| Timeout desde container | Sin host-gateway ni red compartida | Opción A o B arriba |
| 307 en POST `/mcp/` | Trailing slash | Usar `/mcp` sin `/` final |
| 406 Not Acceptable | Falta `Accept: text/event-stream` | Header correcto en el cliente |
| health 503 | Modelo/embedder aún cargando | Esperar startup (~30–90s primera vez) |
