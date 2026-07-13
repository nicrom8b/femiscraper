# ADR 0001: Monolito modular con dos imágenes de deployment (batch/serve)

## Estado

Aceptada — 2026-07-10

## Contexto

`femiscraper` es un prototipo de Trabajo Final con:

- **1 desarrollador** (sin equipo, sin turnos de guardia ni ownership compartido)
- **1 consumidor del sistema RAG**: el servidor MCP (`mcp-serve`), usado localmente para demos y para agentes compatibles con MCP
- **Corpus de ~1.5k artículos** (10 medios de Jujuy, sección policiales), lejos de cualquier escala que justifique particionamiento horizontal

Hasta este change, una sola imagen Docker empaquetaba todo: scrapers, classifier TF-IDF+LR y el stack de embeddings (`sentence-transformers`, que arrastra PyTorch, ~2-3 GB en el caso CPU y más aún con extras CUDA). Los procesos batch (`scrape`, `classify`) nunca generan ni consumen embeddings pero pagaban el peso completo en build, pull y arranque de cada corrida.

Con el scraping programado en el horizonte (`ingest` 2×/día vía cron — ver changes `add-ingest-command` y `add-ingest-scheduler`), cada corrida batch levantaría una imagen ~10× más pesada de lo necesario solo para invocar `requests` + `BeautifulSoup4`.

El informe del TF además necesita una decisión de empaquetado justificada: se evaluó separar el pipeline de ingesta y el servicio RAG/MCP como microservicios en repos o paquetes independientes.

## Decisión

**Monolito modular con deployables separados**: un único codebase, un único `pyproject.toml`/`uv.lock`, un `Dockerfile` multi-stage con dos targets:

- **`batch`**: `uv sync --frozen --no-dev` (sin el extra `ml`). Corre `scrape`, `classify`, `sample`, `stats` (y el futuro `ingest`).
- **`serve`**: `uv sync --frozen --no-dev --extra ml`. Corre `embed`, `search`, `mcp-serve`.

El único extra opcional es `ml` (`sentence-transformers`). El resto de las dependencias (`scikit-learn` para `classify`, `mcp`/`uvicorn` para el servidor) quedan en core porque son livianas o las usa el camino batch.

### Alternativa descartada: microservicios (repos/paquetes separados)

Descartada en sesión de diseño 2026-07-10. No hay drivers reales para el split:

- Un solo desarrollador — no hay fricción de coordinación entre equipos que un límite de servicio resolvería
- Un solo consumidor (MCP) — no hay múltiples clientes con necesidades de escalado o despliegue distintas
- El acoplamiento real entre ingesta y RAG es el **schema de la tabla `noticias`**, y ese acoplamiento no desaparece con el split — solo se vuelve implícito (dos codebases que deben coincidir en la definición de columnas) en vez de explícito (un solo `models.py` + Alembic compartidos)
- El overhead de repos/paquetes separados (versionado independiente, publicación, sincronización de contratos) no paga ningún beneficio con esta escala

## Criterios medibles para una futura extracción a microservicios

Revisar esta decisión si se cumple **cualquiera** de:

1. **Más de 1 equipo** trabajando sobre el codebase con necesidad de releases independientes
2. **Más de 1 consumidor no-MCP** del sistema RAG (e.g. una API HTTP pública, un dashboard) con SLAs de disponibilidad distintos a los del scraping batch
3. **Escalado asimétrico de retrieval**: el servicio de búsqueda necesita escalar horizontalmente (múltiples réplicas) mientras que la ingesta sigue siendo un cron job simple

## Camino de extracción

El corte natural, cuando llegue el momento, es por la base de datos: **ingest escribe, RAG lee**. `NoticiaRepository` ya es el único punto de acceso a la tabla `noticias` desde ambos lados, así que la extracción sería:

1. Mover `femiscraper/scrapers/`, `femiscraper/pipeline/`, `femiscraper/classifier/` a un servicio `ingest`
2. Mover `femiscraper/embeddings/`, `femiscraper/rag/`, `femiscraper/mcp_server/` a un servicio `rag`
3. Ambos servicios comparten `femiscraper/storage/` (o un paquete `femiscraper-storage` publicado) y la migración Alembic — el schema sigue siendo el contrato, ahora explícito entre dos repos

## Tamaños medidos (2026-07-10)

```
REPOSITORY    TAG       SIZE
femiscraper   batch     723MB
femiscraper   serve     8.4GB
```

El tamaño de `batch` es mayor al estimado original en el diseño (~300-400 MB) por las capas base (Python slim + `curl` + `uv`) y dependencias core no triviales (`scikit-learn`, `scipy`). Sigue siendo ~12× más liviano que `serve`.

El tamaño de `serve` (8.4 GB) es sustancialmente mayor al estimado original (~3 GB): `sentence-transformers` resuelve por default el wheel de PyTorch con soporte CUDA completo (`nvidia-cublas`, `nvidia-cudnn`, etc.), aunque el código de este proyecto fuerza `device="cpu"` en todos los usos de `LocalEmbedder`. Reducir esto a un wheel CPU-only de PyTorch es una optimización independiente de esta decisión de empaquetado (monolito vs. microservicios) — queda fuera de alcance de este change y documentado aquí como oportunidad futura.

## Scheduler de ingesta: crond-en-compose vs. Ofelia vs. cron del host

Change `add-ingest-scheduler`. El disparador de `ingest` (2×/día) debía vivir dentro del stack declarado en `docker-compose.yml`, no en configuración externa al repo — mismo principio de dev/prod parity que motiva este ADR.

| Opción | Veredicto |
|---|---|
| **`docker:cli` + `crond` invocando `docker compose run`** (elegida) | Los jobs reutilizan la definición de servicios del compose (env_file, red, imagen) — una sola fuente de verdad. |
| Ofelia (scheduler docker-native por labels) | Los jobs se definen en labels (`ofelia.job-run.x.image/.environment/...`) → duplica `DB_URL`, red y demás config que el compose ya declara. Dos fuentes de verdad. |
| Cron del host | Rompe dev/prod parity: el stack deja de ser autocontenido en compose; el deploy a un VPS requiere tocar el crontab del host a mano en vez de `docker compose up`. |

**Trade-off aceptado — socket de Docker montado:** el servicio `scheduler` monta `/var/run/docker.sock` para poder invocar `docker compose run --rm ingest-job`. Esto le da al contenedor control total del daemon Docker del host (equivalente a root en el host) — cualquier proceso dentro de `scheduler` puede crear, inspeccionar o destruir cualquier contenedor, incluido montar volúmenes arbitrarios del host. Aceptable en el VPS single-tenant de este proyecto (sin otros tenants ni cargas de terceros compartiendo el daemon); mitigado parcialmente porque `scheduler` corre bajo `profiles: ["cron"]` — no se levanta en dev salvo pedido explícito (`docker compose --profile cron up -d`). Si el proyecto alguna vez corriera en infraestructura multi-tenant, esta decisión debe revisarse (alternativa: un sidecar con acceso acotado vía un proxy del socket, o volver a Ofelia pese a la duplicación de config).

## Consecuencias

- El riesgo principal es un import module-level accidental de `sentence_transformers` en el camino batch, que rompería la imagen liviana en runtime. Mitigado por: `_make_local_embedder()` hace el import de forma lazy (dentro de la función, no a nivel de módulo) y falla con mensaje accionable si el extra no está instalado; el pipeline de verificación de build (`scrape --help`, `classify --dry-run`, `import sentence_transformers` debe fallar) queda documentado como check pre-release.
- Sin cambios de comportamiento para quien usa la imagen `serve` — equivale a la imagen monolítica anterior.
- Sin migraciones Alembic — no hay cambios de schema.
