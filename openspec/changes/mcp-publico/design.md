## Context

```
hoy:      chatbot-api ──red siempre_vivas_net──► femiscraper-mcp:8001/mcp
          host: 127.0.0.1:8001 (solo local)

después:  chatbot-api ──red siempre_vivas_net─────────────────────► femiscraper-mcp:8001/mcp
          cliente MCP ──HTTPS──► caddy-edge ──red caddy_edge──────►   (origen "interno")
          (Claude, Codex,        + X-Siempre-Vivas-Origen: publico      (origen "publico":
           OpenCode…)            + X-Forwarded-For: <ip real>            límite + registro)
                                                                    └─► mcp_consultas (Postgres)
```

- `femiscraper/mcp_server/server.py`: `FastMCP("femiscraper")` con `mcp` 1.27.2, 5 tools async
  que abren una sesión SQLAlchemy corta. Sin autenticación ni límite (ARCHITECTURE § 9.1, limitación
  9).
- `buscar_noticias` calcula el embedding de la consulta con e5 en CPU (`EMBEDDING_THREADS=2`). Las
  otras tools son consultas SQL.
- Los subdominios del proyecto (`chat.`, `analytics.`) se publican con labels de
  `caddy-docker-proxy` y un contenedor `oznu/cloudflare-ddns` por nombre, en modo DNS-only.

## Goals / Non-Goals

**Goals:** que periodistas e investigadoras usen el MCP desde sus asistentes sin registrarse; que el
uso público no pueda saturar el servidor; saber qué se consulta y desde qué origen, sin guardar IPs;
que el chatbot no note el cambio.

**Non-Goals:** autenticación o claves; cambiar las tools; analítica de quién es cada persona.

## Decisions

### 1. Límite en la aplicación, no en el proxy

El límite y el registro se aplican dentro del servidor MCP, envolviendo cada tool.

- **Rate limit de Caddy:** necesita el módulo `caddy-ratelimit`, que no está en la imagen
  `caddy-docker-proxy`. Recompilar Caddy afecta a todos los sitios del server. Además, Caddy no
  distingue una llamada a tool de un `tools/list` o un ping.
- **Proxy de Cloudflare:** obligaría a pasar el subdominio a proxied. `www.` ya falla con 525 por
  ese camino, y el límite de Cloudflare cuenta requests HTTP, no llamadas a tools.
- **En la app:** sabe qué tool se llama y con qué argumentos, que es lo mismo que necesita el
  registro.

### 2. Envoltorio por tool con `Context`

Cada tool recibe `ctx: Context`. FastMCP lo excluye del schema, así que el contrato de las tools no
cambia. Un decorador `consulta_registrada(nombre)` hace todo, en este orden:

1. Lee el origen y la IP de `ctx.request_context.request.headers`, y el cliente de
   `ctx.session.client_params.clientInfo`.
2. Si el origen es `publico`, aplica la ventana por minuto y por hora (contadores en memoria por
   identidad, con `deque` de timestamps). Si se pasa, lanza `ToolError`.
3. Si es `buscar_noticias` pública, espera un lugar en `asyncio.Semaphore(2)`, con 30 s de tope.
4. Ejecuta la tool y mide la duración.
5. Escribe la fila en `mcp_consultas` en un thread (`asyncio.to_thread`), sin propagar errores.

Los contadores en memoria alcanzan porque el MCP es un único proceso uvicorn. Si se reinicia, el
límite se reinicia: es aceptable.

Alternativa descartada: un middleware ASGI que parsee el JSON-RPC del body. Con HTTP Streamable,
los mensajes y las respuestas SSE se mezclan, y habría que duplicar lo que FastMCP ya resuelve.

### 3. Origen por header puesto por Caddy

- Caddy agrega `X-Siempre-Vivas-Origen: publico` con `header_up`, que pisa cualquier valor que
  mande el cliente. Usa `X-Forwarded-For`, que sin `trusted_proxies` contiene la IP real, porque el
  DNS no pasa por el proxy de Cloudflare.
- El único camino público es Caddy: el puerto del host queda en `127.0.0.1`. Un contenedor de la
  red interna podría mandar el header, pero son servicios propios.
- Si algún día el subdominio pasa por el proxy de Cloudflare, la identidad debería salir de
  `CF-Connecting-IP`.

### 4. Seudonimización de la IP

Se guarda `hmac_sha256(MCP_SAL_IP + fecha_utc, ip)[:16]`:
- permite contar clientes distintos por día y ver si uno abusa;
- no permite seguir a una persona entre días ni recuperar la IP sin el secreto.

`MCP_SAL_IP` es obligatoria cuando hay tráfico público: sin ella, el servidor rechaza las llamadas
públicas en vez de guardar un hash débil.

### 5. Registro de todo, con origen

Se registran también las llamadas del chatbot (`interno`), para comparar el uso público con el uso
desde el chatbot. Es lo que se pidió: "qué consultas llegan directo al MCP sin pasar por el
chatbot". El chatbot ya guarda su propio desglose de tools en `messages.tool_calls`; esta tabla es
la vista del lado del corpus.

Esquema de `mcp_consultas`:
`id`, `creado_en timestamptz`, `origen text`, `tool text`, `argumentos jsonb`,
`n_resultados int null`, `duracion_ms int`, `error bool`, `error_msg text null`,
`cliente text null`, `sesion text null`, `identidad text null`.
Índice: `(creado_en)`.

### 6. Instrucciones de uso cuidado

El campo `instructions` de `FastMCP` viaja en `initialize`, y los asistentes lo incorporan al
contexto. Es el equivalente, para el MCP, de las reglas de tono del chatbot. Texto breve, en
castellano.

## Risks / Trade-offs

| Riesgo | Mitigación |
|---|---|
| Uso intensivo de `buscar_noticias` satura la CPU (el server ya se reinició una vez) | Máximo 2 búsquedas públicas a la vez; límite por IP; el chatbot no espera |
| Muchas IPs distintas (abuso distribuido) | El semáforo global acota la CPU igual; el registro permite detectarlo y, si hace falta, pasar a claves (fuera de alcance) |
| Clientes con sesión vieja tras reiniciar el MCP (`Session not found`) | Los clientes MCP reinician la sesión; el chatbot ya tiene la regla de reiniciarse después del MCP |
| Las respuestas exponen nombres de víctimas fuera del chatbot | Son noticias publicadas; las instrucciones piden tratamiento cuidado; la landing explica el uso responsable |
| El registro guarda consultas que pueden incluir nombres | Retención de 180 días; sin IP; acceso solo por el comando en el server |
| Un header falso desde la red interna | Solo servicios propios están en esa red |

## Migration Plan

1. Migración `0013` (crear `mcp_consultas`).
2. Construir la imagen `serve` **en el Mac para amd64** y cargarla con `docker load`, como se hizo
   con el chatbot. Compilar en el server instala dependencias ML y carga la CPU.
3. Definir `MCP_SAL_IP` en el `.env` del server.
4. Crear el contenedor `cloudflare-ddns-siemprevivas-mcp` (`SUBDOMAIN=mcp`, `PROXIED=false`) en
   `/data/nicro/docker-services/ddns`.
5. `docker compose up -d femiscraper-mcp`, y después reiniciar `chatbot-api-1`, que es la regla del
   chatbot tras recrear el MCP.
6. Verificar: `/health`; `claude mcp add` contra `https://mcp.siempre-vivas.com/mcp`; una búsqueda;
   el límite (11 llamadas en un minuto); las filas en `mcp_consultas` con origen correcto; el smoke
   del chatbot.

Rollback: sacar los labels y la red `caddy_edge` del servicio y recrearlo. La tabla puede quedar.

## Open Questions

- ¿Hay que avisar del lanzamiento a alguien (equipo, UNJu) antes de publicar el subdominio?
