# femiscraper

[![CI](https://github.com/nicrom8b/femiscraper/actions/workflows/ci.yml/badge.svg)](https://github.com/nicrom8b/femiscraper/actions/workflows/ci.yml)
[![Licencia: GPL v3](https://img.shields.io/badge/licencia-GPLv3-blue.svg)](LICENSE)
[![MCP público](https://img.shields.io/badge/MCP-mcp.siempre--vivas.com-6f42c1)](#servidor-mcp)
[![Citar](https://img.shields.io/badge/citar-CITATION.cff-green)](CITATION.cff)

Recolección, clasificación y búsqueda semántica de noticias sobre femicidios y violencia de género
en la provincia de Jujuy (Argentina), expuestas a agentes conversacionales mediante el
**Model Context Protocol (MCP)**.

Es el backend del Trabajo Final *Sistema RAG+MCP para extracción de noticias sobre femicidios en
Jujuy* (Licenciatura en Ingeniería Informática, Facultad de Ingeniería, Universidad Nacional de
Jujuy). En producción lo consume el chatbot del proyecto de extensión
[Siempre Vivas](https://chat.siempre-vivas.com), y cualquier cliente MCP puede consultarlo en
`https://mcp.siempre-vivas.com/mcp` (ver [Servidor MCP](#servidor-mcp)).

- **Autor:** Jorge Justino Riera (LU 5575)
- **Director:** Dr. José Federico Medrano · **Co-directora:** Dra. Carina Elizabeth Gomez
- **Inicio:** abril de 2026
- **Marco:** metodología de contra-datos de la tesis doctoral de Gómez (2023)

---

## Qué es y para quién

femiscraper construye y mantiene un **corpus de noticias sobre violencia de género y femicidios en
Jujuy** a partir de la sección policiales de 10 medios digitales de la provincia, y lo pone a
disposición de agentes conversacionales mediante el protocolo **MCP** (Model Context Protocol).

Está pensado para un observatorio de violencia de género: quien investiga o acompaña consulta el
corpus en lenguaje natural a través del **chatbot Siempre Vivas**, que usa las tools de este
servidor para encontrar las noticias y citarlas como fuente. Los medios no publican estadísticas
de género, y el registro oficial tiene subregistro: el corpus es un contra-dato construido desde la
cobertura mediática.

## Qué hace

```mermaid
flowchart LR
    MED["10 medios de Jujuy<br/>sección policiales"] --> SCR[scrape]
    SCR --> C1["classify · capa 1<br/>TF-IDF + regresión logística<br/>relevante / irrelevante"]
    C1 -->|relevante| EMB["embed<br/>multilingual-e5-base<br/>pgvector"]
    C1 -->|irrelevante| X((descartada))
    EMB --> C2["extraer · capa 2<br/>DeepSeek V4.1 Flash<br/>tipo_caso + campos UFEM"]
    C2 -->|no_aplica| X
    EMB --> MCP["servidor MCP :8001<br/>5 tools"]
    C2 --> MCP
    MCP --> CB["chatbot Siempre Vivas"]
```

1. **Scraping** de 10 medios (`scrape`), con deduplicación por URL.
2. **Capa 1** (`classify`): clasificador binario de relevancia temática. F1(`relevante`) = 0,806 ±
   0,103 en validación cruzada anidada (`docs/calibracion-umbral.md`).
3. **Embeddings** (`embed`): solo las relevantes, con `intfloat/multilingual-e5-base` (768
   dimensiones) en PostgreSQL + pgvector con índice HNSW. Cada nota se indexa completa: se limpia
   el relleno, se parte en fragmentos solapados y se guarda un vector por fragmento con el título
   antepuesto (la búsqueda devuelve notas, puntuadas por su mejor fragmento).
4. **Capa 2** (`extraer`): un LLM (DeepSeek V4.1 Flash vía OpenCode Go; V4 Flash hasta fines de
   octubre de 2026) clasifica `tipo_caso`
   (`femicidio`, `tentativa`, `contexto`), extrae campos UFEM (víctima, agresor, vínculo,
   modalidad, lugar, estado judicial) y rechaza como `no_aplica` los falsos positivos de la capa 1.
   F1 macro 0,928 contra 73 etiquetas doradas con el prompt v5; la v7, vigente, da 0,927 y 0,928
   en dos corridas con V4.1 (`docs/capa2-llm.md`).
5. **Servidor MCP** (`mcp-serve`): 5 tools de búsqueda semántica, léxica, por filtros, detalle y
   agregados.

Las cuatro primeras etapas corren juntas con `ingest`, dos veces por día, desde un scheduler en
Docker. Corpus al 19 de diciembre de 2026: 21.589 noticias publicadas desde enero de 2021, de las
cuales 2.645 son relevantes, todas indexadas en 6.404 fragmentos.

Detalle técnico completo: **[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## Requisitos

- Python 3.13 y [uv](https://docs.astral.sh/uv/)
- Docker y Docker Compose (Postgres siempre corre en Docker, también en desarrollo)
- Para `embed`, `search`, `mcp-serve` e `ingest`: el extra `ml` (descarga PyTorch y el modelo e5,
  ~1,1 GB)
- Para la capa 2: el extra `llm` y una credencial de OpenCode Go

## Instalación local

```bash
# 1. Configuración
cp .env.example .env          # completar los valores (ver "Variables de entorno")

# 2. Postgres + pgvector (publicado solo en 127.0.0.1:5432)
docker compose up -d postgres

# 3. Dependencias
uv sync                        # core: scraping, capa 1, MCP
uv sync --extra ml --extra llm # embeddings y capa 2

# 4. Schema
uv run alembic upgrade head
```

> La capa 1 necesita `models/classifier.joblib`, que **no está en git**. Se genera con `train` a
> partir del dataset etiquetado (ver "Comandos").

## Uso con Docker

El `Dockerfile` tiene tres targets (ver [ADR 0001](docs/adr/0001-monolito-modular.md)):

| Target | Para qué | Servicio en `docker-compose.yml` |
|---|---|---|
| `batch` | `scrape`, `classify`, `sample`, `stats` (sin PyTorch) | `app` (profile `app`) |
| `serve` | `embed`, `search`, `mcp-serve`, `ingest`, `extraer` (extras `ml` y `llm`) | `femiscraper-mcp`, `ingest-job` (profile `jobs`) |
| `scheduler` | `crond` que dispara `ingest-job` | `scheduler` (profile `cron`) |

```bash
docker compose build

# Servidor MCP (y Postgres)
docker compose up -d postgres femiscraper-mcp
curl -sf http://127.0.0.1:8001/health          # {"status":"ok"} cuando cargó el modelo

# Una ingesta completa, a mano
docker compose run --rm ingest-job

# Ingesta programada (06:00 y 13:00, hora de Jujuy)
docker compose --profile cron up -d scheduler
docker logs --tail 200 femiscraper-scheduler-1

# Un comando suelto con la imagen liviana
docker compose run --rm app python -m femiscraper.main scrape --fuente eltribuno
```

Requisitos y advertencias del despliegue:

- `femiscraper-mcp` se une a la red externa `siempre_vivas_net` (la del chatbot). Si no existe:
  `docker network create siempre_vivas_net`.
- El scheduler monta el proyecto en el mismo path absoluto que el host y `scripts/crontab` tiene ese
  path escrito en cada línea: **al desplegar en otro host, editar el path del crontab** y levantar
  el scheduler parado en la raíz del proyecto. Editar el crontab requiere
  `docker compose --profile cron restart scheduler`.
- Después de tocar el CLI, las migraciones, las dependencias o `data/prompt_ufem.md`, **reconstruir
  las imágenes `serve`** (`docker compose build ingest-job femiscraper-mcp`) y recrear el MCP con
  `docker compose up -d --no-deps femiscraper-mcp`; después reiniciar `chatbot-api-1`, que no se
  reconecta solo a un MCP recreado. Correr
  el comando en el host no actualiza el camino automatizado (ver
  [postmortem del scheduler](docs/postmortem-scheduler-crond.md)).

## Comandos de la CLI

`uv run python -m femiscraper.main <subcomando> [flags]` (en Docker: `python -m femiscraper.main …`).

| Subcomando | Flags principales | Qué hace |
|---|---|---|
| `scrape` | `--fuente ID` o `--all`, `--desde YYYY-MM-DD`, `--hasta YYYY-MM-DD`, `--ids DESDE-HASTA` (solo `jujuyalmomento`), `--sitemap` (solo `pregon`, con `--desde`) | Scrapea un medio o los 10; la ventana opcional overridea `FECHA_LIMITE` solo en esa corrida. `--ids` y `--sitemap` recuperan huecos de medios que solo exponen sus últimas páginas |
| `stats` | — | Cantidad y rango de fechas por medio |
| `sample` | `--n 48`, `--seed 42`, `--output dataset_labels.csv`, `--fuente` | Exporta una muestra para etiquetar |
| `train` | `--csv`, `--label-col etiqueta`, `--output models/classifier.joblib` | Entrena la capa 1 y muestra métricas de CV |
| `classify` | `--model`, `--batch-size 256`, `--dry-run` | Capa 1 sobre lo `sin_clasificar` |
| `embed` | `--model`, `--batch-size 32`, `--include-unclassified`, `--dry-run`, `--reindexar`, `--threads`, `--ruta-modelo` | Indexa las relevantes pendientes: la nota completa en fragmentos con el título. `--reindexar` regenera todo el índice |
| `search` | `"consulta"`, `--top-k 5`, `--fuente`, `--clasificacion`, `--fecha-desde`, `--fecha-hasta`, `--output json\|text` | Búsqueda semántica desde la terminal |
| `extraer` | `--dry-run`, `--limit N`, `--umbral`, `--model`, `--force`, `--todas`, `--reset-llm` | Capa 2 sobre relevantes |
| `ingest` | `--retries 1`, `--backoff-base 30`, `--model`, `--classifier-model` | `scrape → classify → embed → extraer` con lock y resumen |
| `mcp-serve` | `--host`, `--port`, `--model` | Servidor MCP HTTP Streamable |
| `mcp-consultas` | `--dias 7` | Resumen de las consultas al MCP por día, origen y tool |
| `mcp-purgar-consultas` | — | Borra las consultas más viejas que `MCP_RETENCION_DIAS` (lo corre el cron) |

Ejemplos:

```bash
uv run python -m femiscraper.main scrape --all
uv run python -m femiscraper.main stats

# Backfill histórico (no toca FECHA_LIMITE ni la ingesta diaria)
uv run python -m femiscraper.main scrape --fuente todojujuy --desde 2021-01-01
uv run python -m femiscraper.main scrape --fuente somosjujuy --desde 2021-01-01 --hasta 2024-12-31

# Recuperar un hueco de ingesta en medios sin archivo navegable:
# Jujuy al Momento por ids correlativos (-nNNNNNN), filtrando por sección Policiales
uv run python -m femiscraper.main scrape --fuente jujuyalmomento --ids 210262-211274 --desde 2026-11-22 --hasta 2026-12-16
# Pregón por su sitemap (notas propias, sección Policial; dedup por id de nota)
uv run python -m femiscraper.main scrape --fuente pregon --sitemap --desde 2026-11-06 --hasta 2026-12-09

# Capa 1: entrenar con la columna binaria y clasificar
uv run python -m femiscraper.main train --csv dataset_labels_binario.csv \
    --label-col "Clasificador Binario" --output models/classifier.joblib
uv run python -m femiscraper.main classify

# Embeddings
uv run python -m femiscraper.main embed --dry-run
uv run python -m femiscraper.main embed
uv run python -m femiscraper.main embed --reindexar   # regenera todo el índice (no en el servidor)

# Búsqueda
uv run python -m femiscraper.main search "femicidio en Perico" --top-k 5 --output text

# Capa 2
uv run python -m femiscraper.main extraer --dry-run    # tamaño de la cola
uv run python -m femiscraper.main extraer --limit 100  # lote parcial (retomable)
uv run python -m femiscraper.main extraer --reset-llm  # devuelve lo del LLM a la cola; no toca las manuales

# Todo junto (lo que corre el scheduler)
uv run python -m femiscraper.main ingest

# Servidor MCP local
uv run python -m femiscraper.main mcp-serve --host 127.0.0.1 --port 8001
```

Notas:

- `--force` en `extraer` sobrescribe también las 73 etiquetas manuales de `tipo_caso`.
- `embed --model` acepta otros modelos registrados (`voyage-3`, `text-embedding-3-small`, mpnet,
  BETO), pero la columna es `vector(768)`: los de 1024 y 1536 dimensiones fallan hasta que haya una
  migración.
- `ingest` termina con exit 0 si todas las etapas anduvieron (o si otra ingesta tenía el lock) y 1
  si alguna falló.

## Servidor MCP

HTTP Streamable en `http://<host>:8001/mcp`, health en `/health`. Es público en
`https://mcp.siempre-vivas.com/mcp`: sin registro, con un límite por cliente (60 llamadas por
minuto, 600 por hora) y registro de cada consulta en `mcp_consultas`, con la IP seudonimizada. Lo
público entra solo por Caddy; el puerto del host se publica en `127.0.0.1` y el chatbot entra por la
red interna, sin límite. Detalle en `ARCHITECTURE.md` § 9.1.

```bash
# Agregarlo a Claude Code
claude mcp add --transport http siempre-vivas https://mcp.siempre-vivas.com/mcp

# Uso del MCP: llamadas por día, origen (publico/interno) y tool
uv run python -m femiscraper.main mcp-consultas --dias 7
```

| Tool | Parámetros | Devuelve |
|---|---|---|
| `buscar_noticias` | `query`, `top_k=5` (1–100), `clasificacion[]`, `fuente[]`, `fecha_desde`, `fecha_hasta`, `tipo_caso[]` | Noticias más similares (snippet, `rank`, `distancia`) |
| `consultar_caso` | `id` (de noticia) | Noticia completa con `departamento`, `victimas`, `agresores`, `lugares` |
| `estadisticas` | `fecha_desde`, `fecha_hasta` | Totales por clasificación, fuente y departamento (cuenta notas) |
| `listar_por_filtros` | `fuente`, `departamento`, `fecha_desde`, `fecha_hasta`, `clasificacion[]`, `tipo_caso[]`, `limit=50` (1–200), `offset=0` | Listado por fecha descendente, con `total` real, `hay_mas` y snippet de 200 caracteres |
| `buscar_texto` | `termino`, `limit=20` | Coincidencia literal en título o contenido |

Cada noticia trae `tipo_caso` y `requiere_revision`; `tipo_caso[]` acepta `femicidio`,
`tentativa` y `contexto` e incluye las abstenciones de la capa 2. Los campos UFEM no se exponen.
Las tools devuelven **notas, no casos** y lo dicen en su descripción
(`openspec/changes/exponer-tipo-caso-mcp`). Clientes: `.mcp.json` (Claude Code) y `opencode.json`
(OpenCode) ya apuntan a `http://localhost:8001/mcp`; más en `docs/mcp-client-config.md` y
`docs/mcp-chatbot-sv-conexion.md`.

## Variables de entorno

Se leen de `.env` (plantilla: `.env.example`). **No commitear `.env`** ni copiar credenciales a la
documentación.

| Variable | Obligatoria | Default | Uso |
|---|---|---|---|
| `DB_URL` | sí | — | URL de Postgres desde el host (`postgresql+psycopg://femiscraper:<contraseña>@localhost:5432/femiscraper`). En los contenedores, el compose la arma con host `postgres` |
| `POSTGRES_PASSWORD` | sí (Docker) | — | Contraseña del contenedor `postgres`; debe coincidir con la de `DB_URL` |
| `FECHA_LIMITE` | no | `2025-01-01` | Fecha mínima de publicación a scrapear |
| `LOG_LEVEL` | no | `INFO` | Nivel de logs |
| `DELAY_ARTICULO` / `DELAY_PAGINA` | no | `2.0` / `3.0` | Pausas entre requests (s) |
| `EMBEDDING_MODEL` | no | `intfloat/multilingual-e5-base` | Modelo de embeddings |
| `EMBEDDING_DIM` | no | `768` | Dimensión del vector (debe coincidir con el schema) |
| `EMBEDDING_THREADS` | no | `2` | Tope de hilos de CPU del modelo de embeddings |
| `EMBEDDING_MODEL_PATH` | no | vacío | Directorio local con los pesos del modelo |
| `MCP_HOST` / `MCP_PORT` / `MCP_PATH` | no | `0.0.0.0` / `8001` / `/mcp` | Servidor MCP |
| `MCP_SAL_IP` | sí (producción) | vacío | Secreto para seudonimizar la IP de las consultas públicas. Sin él, se rechazan |
| `MCP_LIMITE_POR_MINUTO` / `MCP_LIMITE_POR_HORA` | no | `60` / `600` | Límite de llamadas a tools por cliente público |
| `MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS` | no | `2` | Tope de `buscar_noticias` públicas a la vez |
| `MCP_RETENCION_DIAS` | no | `180` | Días que se guardan las consultas al MCP |
| `MCP_HOSTS_PERMITIDOS` | no | `mcp.siempre-vivas.com`, `femiscraper-mcp:8001`, `localhost:8001`, `127.0.0.1:8001` | Valores de `Host` aceptados (JSON) |
| `OPENCODE_GO_API_KEY` | para la capa 2 | vacío | Credencial de OpenCode Go (se obtiene con `opencode auth login`) |
| `LLM_MODEL` | no | `openai/deepseek-v4-flash` | Modelo de la capa 2 |
| `LLM_BASE_URL` | no | `https://opencode.ai/zen/go/v1` | Endpoint del proveedor |
| `LLM_UMBRAL_CONFIANZA` | no | `0.6` | Por debajo, la capa 2 se abstiene y marca para revisión |
| `LLM_TIMEOUT` / `LLM_NUM_RETRIES` | no | `120.0` / `2` | Timeout y reintentos por llamada |
| `LLM_MAX_TOKENS` | no | `8192` | Tope de tokens por llamada; incluye los tokens de razonamiento del modelo |
| `VOYAGE_API_KEY` / `OPENAI_API_KEY` | no | vacío | Solo para embeddings comerciales (no usados en producción) |

## Tests

```bash
docker compose up -d postgres
uv run alembic upgrade head
uv run pytest                     # suite completa (~690 tests)
uv run pytest -m "not slow"       # sin los tests que cargan el modelo e5 real
uv run pytest tests/rag/test_integration.py -m slow   # requiere el modelo en /tmp/multilingual-e5-base (si falta, se saltean)
./scripts/setup_e5_model.sh       # descarga ese modelo con curl
uv run ruff check femiscraper/ tests/
uv run alembic check              # models.py en sync con las migraciones
```

> [!caution]
> Los tests usan el `DB_URL` del `.env`. **Nunca correr `pytest` contra la base de producción**:
> algunos caminos commitean y dejan filas (`tests/test_no_deja_basura.py` lo detecta).

## Reproducir las evaluaciones

| Evaluación | Comando | Necesita | Resultado documentado |
|---|---|---|---|
| Calibración del umbral de la capa 1 | `uv run python scripts/calibrar_umbral.py --csv dataset_labels_binario.csv --label-col "Clasificador Binario" --output docs/calibracion-umbral.md` | El CSV binario (no versionado) | `docs/calibracion-umbral.md` |
| Capa 2 contra las 73 doradas | `uv run python scripts/evaluar_capa2.py [--json salida.json]` | Extra `llm` + `OPENCODE_GO_API_KEY` | `docs/capa2-llm.md` |
| Embeddings, BM25 e híbrido | `python scripts/evaluar_retrieval.py --json salida.json --md salida.md` | Extra `ml` y lectura de la base (p. ej., dentro de la imagen `serve`) | `docs/eval_retrieval.md`, `docs/eval_embedders.md` |
| Generación del chatbot | `python scripts/evaluar_generacion_chatbot.py --json salida.json [--url …]` | Acceso al chatbot (crea conversaciones con un `anonymous_id` de evaluación) | Sin documento de resultados en el repo |

El script de retrieval evalúa sobre el corpus congelado (`fecha_scraping < 2026-07-11`). Desde el
2026-10-12 dos notas de esa colección salieron del corpus, así que una nueva corrida usa 204
noticias en vez de 206 (`docs/eval_retrieval.md` § 9).

## Documentación

| Documento | Contenido |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Arquitectura, modelo de datos, clasificación, MCP, despliegue, operación, decisiones y limitaciones |
| [docs/README.md](docs/README.md) | Índice de todos los documentos de `docs/` (resultados, ADRs, postmortems, protocolos) |
| [AGENTS.md](AGENTS.md) / [CLAUDE.md](CLAUDE.md) | Convenciones de desarrollo y de trabajo con agentes de programación, workflow OpenSpec |
| `openspec/specs/` | Especificaciones vigentes por capacidad |
| `openspec/changes/` | Cambios en curso; los terminados en `archive/` |

## No eliminar

| Archivo o directorio | Por qué |
|---|---|
| `openspec/` | Especificaciones e historial de cambios |
| `alembic/versions/` | Historial de migraciones |
| `tests/fixtures/html/` | Snapshots HTML de los medios para los tests |
| `dataset_tipo_caso.csv` | Set dorado de la capa 2 (73 notas) |
| `data/prompt_ufem.md` | Prompt versionado de la capa 2 (lo copia la imagen `serve`) |
| `data/rag_eval_set.yaml` | Set de evaluación de retrieval validado por la co-directora |
| `CLAUDE.md` / `AGENTS.md` | Instrucciones para agentes |

El desarrollo se hizo con agentes de programación (Claude Code y OpenCode) guiados por
especificaciones: cada cambio pasó por una propuesta, un diseño y una lista de tareas en
`openspec/` antes de implementarse. `AGENTS.md`, `CLAUDE.md` y `.claude/` son las instrucciones que
usaron esos agentes y se conservan como parte del método.

## Datos y contenido de terceros

- `dataset_tipo_caso.csv` y `tests/fixtures/html/` incluyen el texto completo de noticias publicadas
  por medios digitales de Jujuy. **Ese contenido pertenece a cada medio**: se incluye solo para
  reproducir las evaluaciones y las pruebas, con fines académicos. La licencia del repositorio cubre
  el código, no esos textos.
- Las noticias nombran a víctimas y a personas imputadas tal como las publicaron los medios. Son
  hechos de violencia de género: no republiques esos datos fuera de contexto ni los uses para
  identificar o exponer a nadie.
- El corpus de producción no se distribuye como archivo; se consulta por el servidor MCP público.
- La planilla con las etiquetas de la capa 1 (`dataset_labels_binario.csv`) no está versionada.

Si representás a un medio y querés que se retire contenido, abrí un
[issue](https://github.com/nicrom8b/femiscraper/issues).

## Cómo citar

Si usás este código o sus resultados, citá el repositorio. GitHub arma la cita a partir de
[`CITATION.cff`](CITATION.cff) (botón *Cite this repository*). En BibTeX:

```bibtex
@software{riera2026femiscraper,
  author  = {Riera, Jorge Justino},
  title   = {femiscraper: recolección, clasificación y búsqueda semántica de noticias sobre femicidios en Jujuy, expuestas mediante MCP},
  year    = {2026},
  version = {1.0.0},
  url     = {https://github.com/nicrom8b/femiscraper},
  license = {GPL-3.0}
}
```

## Licencia

El código se distribuye bajo la licencia [GNU GPL v3](LICENSE). El contenido de las noticias
incluidas en el repositorio pertenece a cada medio (ver
[Datos y contenido de terceros](#datos-y-contenido-de-terceros)).
