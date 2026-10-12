## Why

La capa 2 deja **52 de 717 noticias relevantes** marcadas como dudosas (`requiere_revision`): 13 en
las que el modelo se abstuvo (confianza < 0,6, sin `tipo_caso`) y 39 con tipo asignado que el propio
modelo marcó como dudosas (20 `femicidio`, 16 `contexto`, 3 `tentativa`). Hoy no hay forma de
corregirlas salvo con SQL a mano en producción.

Y aunque se corrijan, **una re-corrida completa de la capa 2 las pisa**: no hay forma de distinguir
un `tipo_caso` corregido por una persona de uno asignado por el modelo. La ingesta diaria no las
toca (procesa solo pendientes), pero `resetear_extraccion_llm` o una corrida sin `solo_pendientes`
sí.

Las correcciones, además, son el insumo más valioso para mejorar la capa 2: cada una es un caso
difícil verificado por una persona.

La capa 2 también **rechaza**: marca `no_aplica`, pasa la noticia a `irrelevante` y la saca del
buscador. Hoy son **384**. La revisión de la corrida de agosto encontró rechazos erróneos (el caso
María Cash, una desaparición que por criterio debería estar), y un rechazo erróneo es más caro que
una dudosa: la noticia deja de existir para el chatbot.

## What Changes

### Datos

- **Migración `0009`**: columnas `tipo_caso_origen` (`llm` | `manual`, default `llm`),
  `revisado_por` (texto) y `revisado_at` (timestamp) en `noticias`.
- **La capa 2 nunca sobrescribe `tipo_caso_origen = 'manual'`**, ni en la ingesta, ni en una
  re-corrida completa, ni en `resetear_extraccion_llm`.

### API de revisión (HTTP, no MCP)

Rutas en el mismo servidor del MCP (`@mcp.custom_route`, como `/health`), **fuera de las tools**:
las tools las usa el modelo del chatbot, y no debe poder cambiar clasificaciones.

- `GET /revision/cola` — dudosas en orden de prioridad: primero sin `tipo_caso`, después
  `femicidio`, `tentativa`, `contexto`; dentro de cada grupo, las más recientes. Devuelve título,
  medio, fecha, URL, extracto, `tipo_caso` y `score_tipo_caso` (para el staff sí es útil).
- `GET /revision/noticias/{id}` — la noticia completa con los campos UFEM.
- `POST /revision/noticias/{id}` — `{tipo_caso, revisado_por}`: fija el tipo, pone
  `requiere_revision = false`, `tipo_caso_origen = 'manual'` y registra quién y cuándo.
- **Autenticación por token** (`REVISION_API_TOKEN`). El puerto ya está ligado a `127.0.0.1` en el
  host; el chatbot llega por la red de Docker.

### Revisión de rechazos

- `GET /revision/rechazos` — las `no_aplica` sin revisar, ordenadas por `score_clasificacion` de la
  capa 1 descendente: las que la capa 1 veía más relevantes son las más probables de ser un error.
- `POST /revision/rechazos/{id}` con una de dos acciones:
  - `confirmar` — el rechazo era correcto: queda `no_aplica`, `tipo_caso_origen = 'manual'` y sale
    de la cola.
  - `devolver` con `tipo_caso` — vuelve a `relevante` con ese tipo y `origen = 'manual'`. No hace
    falta re-embeberla a mano: la próxima ingesta (06:00 o 13:00) la indexa sola, porque
    `pendientes_de_embedding` toma las `relevante` sin embedding.
- La capa 2 nunca vuelve a rechazar una noticia devuelta (`origen = 'manual'`).

### CLI

- `femiscraper revisar-capa2 --listar` y `--id N --tipo femicidio`: lo mismo sin interfaz, para
  correcciones puntuales y para scripts.
- `femiscraper revisar-capa2 --exportar-doradas`: suma las correcciones manuales a
  `dataset_tipo_caso.csv` (hoy 73 noticias), sin duplicar.

### Mejora de la capa 2 (proceso, no código)

Con el set dorado ampliado, las confusiones que se repitan pasan como ejemplos a una versión nueva
del prompt (v6). Se adopta solo si `scripts/evaluar_capa2.py` no empeora el F1 macro (0,928).

### Indicador

Un endpoint de revisión informa la proporción de dudosas (hoy 52 / 717 = 7,3 %) y la tasa de
rechazos erróneos entre los revisados (devueltos / revisados): el número que hoy falta para decir
cuánto se equivoca la capa 2 al rechazar.

## Fuera de alcance

- **La interfaz.** Va en el staff del chatbot: change `staff-revision-capa2` en `siempre-vivas/chatbot`.

## Capabilities

### New Capabilities

- `revision-capa2`: corrección humana de `tipo_caso` y de los rechazos, su protección frente a
  re-corridas y la
  exportación al set dorado.

### Modified Capabilities

- `storage`: columnas de origen y auditoría; la cola de la capa 2 respeta `manual`.
- `mcp-server`: rutas HTTP de revisión fuera de las tools.
- `cli`: subcomando `revisar-capa2`.

## Impact

- **Migración:** `alembic/versions/0009_*`.
- **Código:** `storage/models.py`, `storage/repository.py`, `llm/batch.py`,
  `mcp_server/server.py` (rutas), `main.py` (CLI).
- **Configuración:** `REVISION_API_TOKEN` en el `.env` de femiscraper y del chatbot.
- **Deploy:** migración + rebuild de `femiscraper-mcp` y de la imagen `batch`. Después, prueba de
  humo del chatbot.
- **Relación:** independiente de `exponer-tipo-caso-mcp`. Se pueden implementar en cualquier orden.
