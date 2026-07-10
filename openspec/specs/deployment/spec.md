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
