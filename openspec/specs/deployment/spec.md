# Deployment Spec

## Purpose

Define el contrato de build y despliegue de las imágenes Docker de femiscraper: separación entre una imagen `batch` (subcomandos de scraping/dataset sin dependencias ML) y una imagen `serve` (subcomandos que requieren embeddings, incluido el servidor MCP).
## Requirements
### Requirement: Imagen batch sin dependencias ML

El sistema SHALL proveer un target de build `batch` en el `Dockerfile` que instale las dependencias core sin el extra `ml`. La imagen resultante SHALL poder ejecutar los subcomandos `scrape`, `classify`, `sample` y `stats`, y SHALL NOT contener el paquete `sentence_transformers`.

#### Scenario: la imagen batch ejecuta scrape
- **WHEN** se ejecuta `docker compose run --rm app python -m femiscraper.main scrape --help`
- **THEN** el comando termina con exit code 0 y muestra la ayuda del subcomando

#### Scenario: la imagen batch no contiene sentence-transformers
- **WHEN** se ejecuta `docker compose run --rm app python -c "import sentence_transformers"`
- **THEN** el comando falla con `ModuleNotFoundError`

#### Scenario: invocar embed en la imagen batch falla con mensaje accionable
- **WHEN** se ejecuta `docker compose run --rm app python -m femiscraper.main embed` (sin `--dry-run`: esa rama termina antes de construir el embedder y no ejercita el guard)
- **THEN** el proceso sale con código no-cero y stderr contiene la instrucción `uv sync --extra ml`

### Requirement: Imagen serve con dependencias ML completas

El sistema SHALL proveer un target de build `serve` que instale las dependencias core más el extra `ml`. La imagen resultante SHALL poder ejecutar todos los subcomandos de la CLI, incluidos `embed`, `search` y `mcp-serve`.

#### Scenario: la imagen serve levanta el servidor MCP
- **WHEN** se ejecuta `docker compose up femiscraper-mcp` y el healthcheck consulta `GET /health`
- **THEN** el endpoint responde 200 con `{"status": "ok"}` una vez cargado el retriever

### Requirement: Servicios de compose usan el target correcto

El `docker-compose.yml` SHALL declarar `build.target: batch` para el servicio `app` y `build.target: serve` para el servicio `femiscraper-mcp`.

#### Scenario: compose build compila ambos targets
- **WHEN** se ejecuta `docker compose build`
- **THEN** ambos servicios compilan, cada uno con su target declarado

### Requirement: Servicio ingest-job efímero y aislado del working tree

El `docker-compose.yml` SHALL declarar un servicio `ingest-job` con build target `serve`, bajo profile `jobs`, sin puertos publicados y sin bind mounts de código fuente. El servicio SHALL ejecutar `python -m femiscraper.main ingest` y terminar (proceso efímero, no long-running).

#### Scenario: ingesta manual con compose run
- **WHEN** se ejecuta `docker compose run --rm ingest-job`
- **THEN** el pipeline de ingesta corre completo y la salida incluye la línea de resumen `TOTAL:`

#### Scenario: el job corre el código de la imagen, no el working tree
- **WHEN** se modifica un archivo local sin rebuild y se ejecuta `docker compose run --rm ingest-job`
- **THEN** el job ejecuta el código empaquetado en la imagen, sin reflejar la modificación local

### Requirement: Scheduler crond en compose con timezone de Jujuy

El `docker-compose.yml` SHALL declarar un servicio `scheduler` (profile `cron`, `restart: unless-stopped`) que ejecute `crond` en foreground con `TZ=America/Argentina/Jujuy`, con el socket de Docker y el proyecto montados, y el crontab del repo (`scripts/crontab`) como crontab de root. La imagen SHALL extender `docker:cli` agregando el paquete `tzdata` — la imagen `docker:cli` pelada no lo incluye, por lo que `TZ=` no tiene ningún efecto sin él (validado empíricamente durante la implementación).

#### Scenario: el scheduler interpreta horarios en hora de Jujuy
- **WHEN** el servicio scheduler está corriendo
- **THEN** `docker compose exec scheduler date` reporta la hora local de Jujuy (UTC-3)

#### Scenario: el scheduler no se levanta en dev por default
- **WHEN** se ejecuta `docker compose up -d` sin profiles
- **THEN** el servicio scheduler no se inicia (requiere `--profile cron`)

### Requirement: Ingesta programada dos veces por día

El crontab versionado en `scripts/crontab` SHALL disparar `docker compose run --rm ingest-job` a las 06:00 y a las 13:00 hora de Jujuy, redirigiendo la salida del job al stdout del scheduler para que sea visible vía `docker compose logs scheduler`.

#### Scenario: corrida programada visible en logs
- **WHEN** crond dispara una corrida programada
- **THEN** `docker compose logs scheduler` contiene la salida del job, incluida la línea `TOTAL:` del resumen de ingest

#### Scenario: corridas solapadas no duplican trabajo
- **WHEN** una corrida programada se dispara mientras otra ingesta sigue corriendo
- **THEN** la nueva corrida hace skip por advisory lock y termina con exit 0

### Requirement: MCP publicado por Caddy
The `femiscraper-mcp` service SHALL join the external network `caddy_edge` and declare the labels that make `caddy-docker-proxy` publish it at `mcp.siempre-vivas.com`, proxying to port 8001 with immediate flush (`flush_interval -1`) and setting the header `X-Siempre-Vivas-Origen: publico`. The host port SHALL stay bound to `127.0.0.1:8001`.

#### Scenario: Acceso público
- **WHEN** a client calls `https://mcp.siempre-vivas.com/mcp`
- **THEN** Caddy serves it with TLS and the request reaches the MCP with origin `publico`

#### Scenario: Puerto del host
- **WHEN** someone connects to the server's public IP on port 8001
- **THEN** the connection is refused

### Requirement: Purgado programado de consultas
The scheduler crontab SHALL run `femiscraper mcp-purgar-consultas` once per day.

#### Scenario: Crontab
- **WHEN** the scheduler starts
- **THEN** its crontab includes a daily entry for the purge command

