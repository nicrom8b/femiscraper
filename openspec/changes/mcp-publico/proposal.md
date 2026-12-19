## Why

Siempre Vivas se presenta como una infraestructura pública de datos y de acceso cuidado a la
información sobre femicidios en Jujuy. Hoy el corpus solo se puede consultar a través del chatbot:
el servidor MCP escucha en `127.0.0.1:8001` y en la red Docker interna. Periodistas e
investigadoras que quieran consultarlo desde sus propios asistentes (Claude, OpenCode, Codex y
otros) no tienen cómo hacerlo.

Publicarlo tal como está no es seguro: no tiene autenticación ni límite de uso, y cada
`buscar_noticias` calcula embeddings e5 en la CPU del mismo servidor que corre el chatbot y la
ingesta (el server ya se reinició una vez por carga). Además, hoy no queda registro de qué se
consulta.

Decisión (Jorge, 2026-12-19): acceso **público, sin registro**, con límite de uso y registro de
consultas.

## What Changes

- **Subdominio público** `mcp.siempre-vivas.com` (`/mcp`, HTTP Streamable) publicado por
  `caddy-edge` con labels en `docker-compose.yml`; registro DNS con un contenedor
  `cloudflare-ddns` más (fuera del repo, como los demás subdominios).
- **Origen de cada request**: Caddy agrega el header `X-Siempre-Vivas-Origen: publico`. Lo que llega
  por la red interna (el chatbot) es `interno`. El puerto del host sigue publicado solo en
  `127.0.0.1`.
- **Límite de uso para el origen público**, por IP: 60 llamadas a tools por minuto y 600 por hora,
  y como mucho 2 `buscar_noticias` públicas a la vez (son las que usan CPU). Al pasarse, la tool
  responde un error claro con el tiempo de espera. El chatbot (`interno`) no tiene límite.
- **Hosts permitidos** explícitos en el transporte (protección contra DNS rebinding):
  `mcp.siempre-vivas.com`, `femiscraper-mcp:8001`, `localhost:8001` y `127.0.0.1:8001`.
- **Registro de consultas** en la tabla `mcp_consultas` (migración `0013`): fecha, origen, tool,
  argumentos (recortados), cantidad de resultados, duración, error, cliente MCP (`clientInfo`) e
  IP **seudonimizada** (HMAC con una sal diaria; la IP nunca se guarda). Retención de 180 días con
  un purgado diario desde el `scheduler`.
- **Instrucciones del servidor** (`instructions` de MCP) con las pautas de uso cuidado: citar la
  fuente y el medio, nombrar a las víctimas como personas y sin detalles morbosos, y advertir
  sobre el subregistro.
- Comando `femiscraper mcp-consultas` para ver un resumen (por origen, tool y día).

## Fuera de alcance

- Claves de acceso o login (quedan preparadas: el límite se aplica por "identidad del cliente",
  que hoy es la IP seudonimizada y mañana puede ser una clave).
- La sección de la landing con los comandos (change `seccion-para-investigar` del repo `landing`).
- Cambios en las tools o en sus respuestas.
- Proxy de Cloudflare (los subdominios del proyecto van en modo DNS-only).

## Capabilities

### New Capabilities

- `mcp-acceso-publico`: origen de cada request, límite de uso público, hosts permitidos e
  instrucciones de uso cuidado.
- `mcp-registro-consultas`: registro, seudonimización, retención y resumen de las consultas.

### Modified Capabilities

- `deployment`: el servicio `femiscraper-mcp` se publica en `mcp.siempre-vivas.com` por Caddy.

## Impact

- Código: `femiscraper/mcp_server/` (middleware de origen y límite, registro), `femiscraper/storage/`
  (modelo y repositorio), `femiscraper/main.py` (comandos), `alembic/versions/0013_*`,
  `femiscraper/config.py`, `docker-compose.yml`, `scripts/crontab`.
- Variables nuevas: `MCP_LIMITE_POR_MINUTO` (60), `MCP_LIMITE_POR_HORA` (600),
  `MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS` (2), `MCP_RETENCION_DIAS` (180), `MCP_SAL_IP` (secreto,
  obligatoria si hay tráfico público).
- Infra: contenedor `cloudflare-ddns-siemprevivas-mcp` en `/data/nicro/docker-services/ddns`.
- El chatbot no cambia: sigue entrando por `http://femiscraper-mcp:8001/mcp`.
