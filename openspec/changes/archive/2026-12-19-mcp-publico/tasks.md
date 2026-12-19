## 1. Tests en rojo

- [x] 1.1 Origen: con y sin `X-Siempre-Vivas-Origen`, identidad desde `X-Forwarded-For`
- [x] 1.2 Límite: la llamada 11 en un minuto falla con `ToolError` (y la 121 en una hora); `tools/list` no cuenta; `interno` sin límite
- [x] 1.3 Semáforo: tercera `buscar_noticias` pública espera o falla a los 30 s; la interna no espera
- [x] 1.4 Registro: fila por llamada con origen, argumentos recortados, resultados, duración, cliente; sin IP; error de escritura no rompe la tool
- [x] 1.5 Seudónimo estable en el día y distinto al siguiente; sin `MCP_SAL_IP` se rechazan las públicas
- [x] 1.6 Hosts permitidos: `Host` desconocido rechazado; `femiscraper-mcp:8001` aceptado
- [x] 1.7 `initialize` trae las instrucciones de uso cuidado
- [x] 1.8 Las 5 tools siguen expuestas con el mismo schema (sin `ctx` en el schema)

## 2. Implementación

- [x] 2.1 `config.py`: `MCP_LIMITE_POR_MINUTO`, `MCP_LIMITE_POR_HORA`, `MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS`, `MCP_RETENCION_DIAS`, `MCP_SAL_IP`, `MCP_HOSTS_PERMITIDOS`
- [x] 2.2 Modelo `McpConsulta`, repositorio y migración `0013_mcp_consultas`
- [x] 2.3 `mcp_server/acceso.py`: origen, identidad seudonimizada, ventanas de límite y semáforo
- [x] 2.4 Decorador `consulta_registrada` aplicado a las 5 tools (con `ctx: Context`)
- [x] 2.5 `FastMCP(..., instructions=..., transport_security=...)` con hosts permitidos
- [x] 2.6 Comandos `mcp-consultas` y `mcp-purgar-consultas`; entrada diaria en `scripts/crontab`
- [x] 2.7 `docker-compose.yml`: red `caddy_edge` y labels de Caddy (`flush_interval -1`, `header_up X-Siempre-Vivas-Origen publico`)

## 3. Calidad y documentación

- [x] 3.1 Suite completa (`pytest`) y lint del repo
- [x] 3.2 Prueba local: MCP real con uvicorn y headers simulados, con el cliente del SDK `mcp` (límite en la 11, host ajeno 421, filas en `mcp_consultas`). `claude mcp add` queda para la verificación pública (4.5)
- [x] 3.3 ARCHITECTURE.md (§ 9.1 y limitación 9), README (variables, subdominio), `.env.example`
- [x] 3.4 Commits en español sin atribución en `feat/mcp-publico`

## 4. Despliegue (con OK explícito)

- [x] 4.1 Migración `0013` en producción
- [x] 4.2 Imagen `serve` construida en el Mac (amd64) y cargada con `docker load`
- [x] 4.3 `MCP_SAL_IP` en el `.env` del server; contenedor `cloudflare-ddns-siemprevivas-mcp`
- [x] 4.4 `docker compose up -d femiscraper-mcp`; reiniciar `chatbot-api-1`
- [x] 4.5 Verificación: `/health`, `claude mcp add` público, búsqueda, límite, filas en `mcp_consultas`, `smoke.mjs` del chatbot

Desplegado el 2026-12-19 (main en 34b8532). Migración 0013 aplicada por psql con el SQL offline de
Alembic; imágenes `serve` reconstruidas en el server con `nice` (la capa de dependencias venía de
caché: 1,5 s); rollback en `femiscraper-*:rollback-6115f8a`. Verificado: `/health` 200 con TLS
válido; `claude mcp add` contra el subdominio conecta y responde (21.589 notas, 2.616 relevantes);
el límite rechaza la llamada 61 del minuto; el chatbot registró sus 5 tools y `smoke.mjs` respondió
con 4 fuentes; `mcp_consultas` separa `publico` (con identidad, cliente `claude-code/…`) de
`interno` (sin identidad ni límite), sin IPs en ninguna fila.
