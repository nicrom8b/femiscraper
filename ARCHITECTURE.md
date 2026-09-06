# Architecture — femiscraper

## Application Overview

**femiscraper** es un pipeline de scraping + clasificación + embeddings + RAG
diseñado para extraer noticias de la sección _policiales_ de 10 medios digitales
de Jujuy, normalizar los artículos, persistirlos en PostgreSQL con vectores
semánticos y exponer el corpus a agentes vía MCP.

El proyecto combina procesos batch (`scrape`, `classify`, `embed`, `sample`,
`ingest`) con un servicio HTTP opt-in: el servidor MCP (`mcp-serve`). El health
endpoint `/health` existe solo para este servicio.

**Versión:** 0.1.0  
**Stack:** Python 3.13 · uv · PostgreSQL 16 + pgvector · SQLAlchemy 2.0 · Alembic · Docker  
**Corpus local típico:** ~1500+ noticias (todas las fuentes policiales)

---

## Technology Stack

| Componente | Tecnología | Versión |
|---|---|---|
| Lenguaje | Python | 3.13 |
| Gestor de paquetes | uv | (lockfile en `uv.lock`) |
| Base de datos | PostgreSQL + pgvector | imagen `pgvector/pgvector:pg16` |
| ORM | SQLAlchemy | ≥2.0.49 |
| Migraciones | Alembic | ≥1.18.4 |
| Scraping HTTP | requests | ≥2.33.1 |
| Parsing HTML | BeautifulSoup4 | ≥4.14.3 |
| Configuración | pydantic-settings | ≥2.13.1 |
| Logging | loguru | ≥0.7.3 |
| Fechas | python-dateutil, dateparser | ≥2.9 / ≥1.4 |
| Driver Postgres | psycopg[binary] | ≥3.3.3 |
| Vectores | pgvector | ≥0.3 |
| Clasificador | scikit-learn (TF-IDF + LR) | ≥1.6 |
| Embeddings locales | sentence-transformers (extra `ml`) | ≥5.5.1 |
| LLM capa 2 | litellm (extra `llm`) + DeepSeek V4 Flash vía OpenCode Go | ≥1.70 |
| MCP server | mcp[cli] + uvicorn | ≥1.27 / ≥0.48 |
| Tests | pytest + pytest-postgresql | ≥9.0 / ≥8.0 |
| Lint | ruff | ≥0.15 |
| Contenedores | Docker + docker-compose | — |

---

## High-level data flow

```mermaid
flowchart TB
    subgraph ingesta["Ingesta automática — `ingest` (scrape → classify → embed → extraer)"]
        MED[Medios digitales<br/>10 fuentes policiales]
        SCR[scrape · F2<br/>extracción y normalización]
        DB[(PostgreSQL<br/>noticias)]
        CLF[classify · capa 1<br/>ML binario TF-IDF + LR<br/>relevante / irrelevante]
        EMB[embed · F4<br/>e5-base → pgvector + HNSW]
        EX[extraer · capa 2<br/>DeepSeek V4 Flash<br/>tipo_caso + UFEM]
    end

    subgraph servicio["Servicio — MCP / RAG"]
        RET[Retriever<br/>búsqueda semántica coseno]
        MCP[MCP tools<br/>HTTP Streamable · :8001/mcp]
        CLI[CLI search · sample · stats]
    end

    MED --> SCR --> DB
    DB --> CLF
    CLF -->|"irrelevante — no se indexa"| X[("descartada")]
    CLF -->|"relevante — compuerta del RAG"| EMB
    EMB --> RET --> MCP
    RET --> CLI
    DB --> EX
    EX -->|"escribe tipo_caso · victima · agresor · vinculo · modalidad"| DB
    MCP --> AG[Agentes · chatbot-sv · OpenCode · Claude]
```

**Dos capas de clasificación, roles distintos:**

- **Capa 1 — `classify` (binaria, ML): es la compuerta del RAG.** Decide `relevante`/`irrelevante`; solo lo `relevante` se embebe e indexa (`pendientes_de_embedding` filtra `clasificacion = 'relevante'`). Es masiva, reproducible y corre con el joblib local.
- **Capa 2 — `extraer` (LLM): enriquece, no gatea.** Corre sobre las mismas `relevante`, como stage final del `ingest` (o bajo demanda), y escribe `tipo_caso` + campos UFEM (`victimas`, `agresores`, `vinculo`, `modalidad`, …). Una noticia entra al RAG tenga o no `tipo_caso`.

Orquestación batch: `ingest` = `scrape → classify → embed → extraer` (con
advisory lock de Postgres anti-solapamiento). La etapa `extraer` (capa 2 LLM)
procesa solo las relevantes sin `tipo_caso` nuevas; si falta `OPENCODE_GO_API_KEY`
degrada graceful (`skipped_sin_key`) y la ingesta continúa.

---

## Project Structure

```mermaid
flowchart TB
    ROOT[femiscraper/]
    ROOT --> MAIN["femiscraper/"]
    ROOT --> ALEMBIC["alembic/versions/"]
    ROOT --> TESTS["tests/"]
    ROOT --> SCRIPTS["scripts/"]
    ROOT --> DOCS["docs/"]
    ROOT --> MISC["models/ · data/ · docker-compose.yml · Dockerfile<br/>pyproject.toml · .env.example · opencode.json"]

    MAIN --> M1["main.py — CLI: scrape · stats · sample · embed · search<br/>mcp-serve · train · classify · ingest · extraer"]
    MAIN --> M2["config.py — Settings (pydantic-settings)"]
    MAIN --> M3["ingest.py — IngestPipeline · advisory_lock · format_resumen"]
    MAIN --> M4["scrapers/ — 10 scrapers + BaseScraper + ScraperRunner"]
    MAIN --> M5["pipeline/ — cleaner · normalizer"]
    MAIN --> M6["dataset/ — DatasetSampler → CSV etiquetado"]
    MAIN --> M7["classifier/ — capa 1 · TF-IDF + LR<br/>trainer · predictor · batch"]
    MAIN --> M8["llm/ — capa 2 · extractor · schemas · prompt<br/>evaluacion · batch (extraer)"]
    MAIN --> M9["embeddings/ — Embedder ABC · local/voyage/openai · pipeline"]
    MAIN --> M10["rag/ — retriever · filters · eval/"]
    MAIN --> M11["mcp_server/ — server · deps · schemas"]
    MAIN --> M12["storage/ — db · models · repository · schemas"]

    ALEMBIC --> AL1["0001_initial · 0002_pgvector · 0003_hnsw<br/>0004_clasificacion_binaria · 0005_score_tipo_caso<br/>0006_llm_fields · 0007_no_aplica_y_revision"]
    SCRIPTS --> SC1["crontab · setup_e5_model.sh · backup/restore · validate_sources.py"]
    DOCS --> DC1["mcp-client-config · mcp-chatbot-sv-conexion<br/>adr/0001-monolito-modular · …"]
```

---

## MCP Server

`femiscraper/mcp_server/server.py` define `FastMCP("femiscraper")` como app ASGI
con HTTP Streamable en `settings.MCP_PATH` (`/mcp`). El subcomando `mcp-serve`
lo arranca con uvicorn (`MCP_HOST`, `MCP_PORT`, `EMBEDDING_MODEL`).

### Tools

| Tool | Backend | Descripción |
|---|---|---|
| `buscar_noticias` | `Retriever` | Retrieval semántico; filtros clasificación/fuente/fechas |
| `consultar_caso` | `obtener_por_id` | Contenido completo + JSONB entidades + campos UFEM (`tipo_caso`, `victimas`, `agresores`, `vinculo`, `modalidad`, …) |
| `estadisticas` | `agregados` | Totales por clasificación, fuente, departamento |
| `listar_por_filtros` | `listar_por_filtros` | Metadatos sin embeddings |
| `buscar_texto` | `buscar_texto` | Lexical en título/contenido (`ILIKE`) |

### Protocolo / paths

- Path canónico **sin** trailing slash: `/mcp` (POST a `/mcp/` → **307**).
- Transport: **HTTP Streamable** (no SSE legacy puro).
- `GET /health` → `200 {"status":"ok"}` si el retriever está listo; `503` en startup.
- Sin auth ni rate limiting (demo local).

### Defaults de bind

| Setting | Default |
|---|---|
| `MCP_HOST` | `0.0.0.0` |
| `MCP_PORT` | **8001** |
| `MCP_PATH` | `/mcp` |

Puerto **8001** (no 8000): en el host de deploy convive con `chatbot-api` en
`:8000`. Clientes: `opencode.json`, `.mcp.json` → `http://localhost:8001/mcp`.

### Deployment

```bash
docker compose up -d postgres femiscraper-mcp
curl -sf http://localhost:8001/health
```

- Imagen target `serve` (incluye extra `ml`).
- Volume `hf_cache` para no re-descargar el modelo e5 en cada restart.
- Healthcheck: `curl -f http://localhost:8001/health` (`start_period: 30s`).
- En `docker-compose.yml`, `postgres` y `femiscraper-mcp` se publican solo en
  `127.0.0.1` (no expuestos a la red). Las credenciales (`POSTGRES_PASSWORD`,
  `DB_URL`) se leen de `.env`, no se hardcodean en el compose.

Integración con chatbot Siempre Vivas: ver
[`docs/mcp-chatbot-sv-conexion.md`](docs/mcp-chatbot-sv-conexion.md).  
Clientes genéricos: [`docs/mcp-client-config.md`](docs/mcp-client-config.md).

Lifespan: carga el `Retriever` (y el embedder) **una sola vez**; cada tool abre
sesión SQLAlchemy corta o reutiliza el singleton.

---

## Scraper Layer

### RawArticle (dataclass)

```python
@dataclass
class RawArticle:
    url: str
    titulo: str
    contenido: str        # texto plano
    contenido_crudo: str  # HTML del cuerpo
    fecha: date
    fuente: str           # ID canónico del medio
```

### BaseScraper (ABC)

- Constructor: `fecha_limite`, `delay_articulo`, `delay_pagina`, `user_agent`, `timeout`
- `fuente` (property) + `scrape(repo=None) -> Iterator[RawArticle]` (generator)
- `_get(url)`: retry backoff `[5s, 15s, 45s]` + jitter; aplica `delay_articulo`
- Todos: `session.verify = False` (certs inválidos en los medios)

### Scrapers (10/10)

| Scraper | Fuente | Estrategia | Detalles |
|---|---|---|---|
| `ElTribunoScraper` | eltribuno | HTML paginado | Fecha desde URL `/YYYY/MM/DD/` |
| `SomosJujuyScraper` | somosjujuy | HTML paginado | Fecha en JSON-LD |
| `JujuyAlMomentoScraper` | jujuyalmomento | HTML paginado | Fecha en JSON-LD |
| `ElSubmarinoScraper` | elsubmarino | HTML, **2 tags** | `femicidio` + `violencia-de-genero` |
| `PregonScraper` | pregon | AJAX | `X-Requested-With`; IDs pueden ser negativos |
| `TodoJujuyScraper` | todojujuy | HTML paginado | Fecha en texto español |
| `QuePasaJujuyScraper` | quepasajujuy | `?page=N` | Fecha español abreviado |
| `JujuyNoticiasScraper` | jujuynoticias | WP REST API | `search=policial` |
| `PortalDelNorteScraper` | portaldelnorte | HTML paginado | Dominio `portaldelnortejujuy.com.ar` |
| `JujuyAlDiaScraper` | jujuyaldia | WP REST API | Cat. policiales id=6; 100 posts/req |

Patrones HTML: `openspec/references/crashscraper-patterns.md`.

### Comportamiento canónico

1. Fetch listado policiales (paginado o API)
2. Extraer URLs/fechas
3. Por URL: si `fecha < fecha_limite` → stop; si `repo.existe(url)` → skip; else fetch + yield
4. Página vacía → break

### ScraperRunner

`ThreadPoolExecutor` (`max_workers = len(scrapers)`), sesión SQLAlchemy por
scraper, `list[ScrapeStats]` (`guardadas` / `duplicadas` / `invalidas`).

---

## Pipeline Layer

- **`cleaner.clean_text`** — texto plano, whitespace, quita boilerplate
- **`normalizer.normalize_date`** — multi-formato (ES, ISO, WP, …)

---

## Storage Layer

### Conexión

```python
engine = create_engine(settings.DB_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
```

PostgreSQL siempre (no SQLite). Dev: `localhost:5432`; containers: host `postgres`.

### Modelo Noticia

Tabla `noticias`:

**Identidad (F2):** `id`, `url` UNIQUE, `fuente`  
**Contenido (F2):** `titulo`, `contenido`, `contenido_crudo`, `fecha`, `fecha_scraping`  
**Clasificación (F3):** `clasificacion` ENUM (`femicidio`|`tentativa`|`irrelevante`|`sin_clasificar`), `score_clasificacion`  
**Entidades NER (F3):** `victimas`, `agresores`, `lugares` (JSONB)  
**UFEM (F3):** `contexto_femicida`, `vinculo`, `modalidad`, `lugar_tipo`, `departamento`, `municipio`, `denuncias_previas`, `estado_judicial`  
**Interseccionalidad (F3):** flags BOOLEAN nullable (`victima_menor`, `_trans`, …)  
**Embeddings (F4):** `embedding vector(EMBEDDING_DIM)`, `embedding_model`, `embedding_at`

**Índices:** `idx_fecha`, `idx_clasificacion`, `idx_fuente`, `idx_departamento`,
GIN `victimas`, HNSW coseno `idx_noticias_embedding_hnsw` (migración `0003`,
post primer embed).

### NoticiaRepository

| Método | Fase | Descripción |
|---|---|---|
| `existe` / `guardar` | F2 | Dedup URL; `(GuardarResult, Noticia \| None)` |
| `sin_clasificar` / `actualizar_clasificacion` | F3 | Clasificador |
| `actualizar_entidades` / `actualizar_contexto_ufem` | F3 | NER / UFEM |
| `contar_por_fuente` / `muestrear_fuente` | F3 | DatasetSampler |
| `pendientes_de_embedding` / `guardar_embedding` | F4 | Pipeline embeddings |
| `buscar_por_similitud` | F4/F5 | ANN coseno (HNSW) |
| `obtener_por_id` | F5/F6 | Detalle caso |
| `agregados` | F5/F6 | Stats por clasificación/fuente/depto |
| `listar_por_filtros` | F5/F6 | Filtros compuestos |
| `por_fuente` / `por_departamento` / `por_rango_fechas` | F5/F6 | Filtros simples |
| `femicidios_confirmados` | F5/F6 | `femicidio` ∪ `tentativa` |
| `buscar_texto` | F5/F6 | Lexical `ILIKE` |

`GuardarResult`: `GUARDADA` | `DUPLICADA` | `INVALIDA`.

Schema solo vía Alembic (`alembic upgrade head`), nunca `create_all()`.

---

## Classifier Layer (F3)

`femiscraper/classifier/`:

| Pieza | Rol |
|---|---|
| `ClassifierTrainer` | Lee CSV etiquetado; pipeline TF-IDF (1–2 grams) + `LogisticRegression(class_weight=balanced)`; CV estratificado; persiste `joblib` |
| `Predictor` | Carga `models/classifier.joblib`; `predict(textos) → list[(label, score)]` |
| `classify_pending` | Batch sobre `sin_clasificar()`; usado por CLI `classify` e `IngestPipeline` |

Entrenamiento:

```bash
uv run python -m femiscraper.main train --csv data/….csv --output models/classifier.joblib
```

El `.joblib` **no** va a git; hay que entrenarlo antes de builds que corran `ingest`.

### Capa 2 — `tipo_caso` + campos UFEM vía LLM (2026-08-30)

> El sub-clasificador estadístico de capa 2 dio **resultado negativo** (precisión
> `femicidio` 0.683 < 0.90 con 73 ejemplos — ver `docs/subclasificador-tipo-caso.md`).
> La capa 2 se implementa con **DeepSeek V4 Flash vía OpenCode Go** (el mismo
> modelo del sv-chatbot, ADR-001 del vault): clasifica `tipo_caso` y extrae los
> campos UFEM en una sola pasada. Evaluación contra las 73 doradas: F1 macro
> **0.908**, precisión `femicidio` **0.92**, cobertura **89%** (`docs/capa2-llm.md`).

`femiscraper/llm/`:

| Pieza | Rol |
|---|---|
| `ExtractorLLM` | 1 llamada/noticia (LiteLLM, temperature 0.1) → `ResultadoExtraccion` (JSON validado con Pydantic) |
| `schemas.py` | `ResultadoExtraccion`: `tipo_caso`, `confianza`, `requiere_revision`, campos UFEM + flags interseccionales |
| `prompt.py` | Lee el prompt versionado `data/prompt_ufem.md` |
| `evaluacion.py` | Mide el LLM contra `dataset_tipo_caso.csv` (73 doradas): cobertura, precisión/recall/F1 por clase, UFEM |
| `batch.py` | `extraer_pendientes()`: cola de relevantes sin `tipo_caso` → extractor → persistencia |

Settings: `LLM_MODEL` (default `openai/deepseek-v4-flash`), `LLM_BASE_URL`
(`https://opencode.ai/zen/go/v1`), `OPENCODE_GO_API_KEY`, `LLM_UMBRAL_CONFIANZA`.

Uso:

```bash
uv run python -m femiscraper.main extraer --dry-run        # contar cola
uv run python -m femiscraper.main extraer --limit 200      # corrida parcial
uv run python -m femiscraper.main extraer --force          # sobrescribir manuales
```

La capa 2 distingue **tres** salidas, no dos (migración `0007`):

| Salida | `tipo_caso` | `requiere_revision` | Efecto |
|---|---|---|---|
| Clasificación | `femicidio` / `tentativa` / `contexto` | `false` | Queda `relevante` e indexada |
| **Rechazo** | `no_aplica` | `false` | Falso positivo de la capa 1 → **degrada a `irrelevante` y se borra el embedding** (sale del índice RAG) |
| **Duda** | `NULL` | `true` | `confianza < LLM_UMBRAL_CONFIANZA` → queda `relevante` y va a revisión manual |

La capa 2 funciona entonces como **segundo filtro** además de sub-clasificador
(decisión de dirección, 2026-08-30): cuando detecta que una noticia no es del
tema, corrige el error de la capa 1 en vez de dejarlo pasar. El `tipo_caso`
`no_aplica` se conserva junto a `llm_model` y `score_tipo_caso` para que el
rechazo sea auditable y reversible.

> El borrado del embedding es necesario, no cosmético: `buscar_por_similitud`
> define el índice como `embedding IS NOT NULL` y solo aplica el filtro de
> `clasificacion` si se lo pasan explícitamente.

Rechazo y duda eran indistinguibles antes de `0007`: ambos dejaban `tipo_caso`
en NULL, y como la cola miraba solo `tipo_caso IS NULL`, las ya procesadas
volvían a la cola en cada corrida. `cola_relevantes(solo_pendientes=True)` ahora
exige además `llm_model IS NULL`.

- Las 73 anotadas a mano **no** se sobrescriben sin `--force` (invariante `tipo_caso IS NOT NULL ⟹ relevante`).
- Auditoría por fila: `llm_model` + `llm_fecha_extraccion` (migración `0006`).

---

## Dataset Layer

`DatasetSampler(repository, n=48, seed=42)`:

- `sample` / `export_csv` → CSV UTF-8 BOM para etiquetado
- Fuentes con `disponibles < n` = **INFO** (fuentes chicas), no WARNING
- `n=48` justificado por piso ~40 ejemplos clase `tentativa` para BERT

---

## Embeddings Layer (F4)

### Embedder ABC

`name`, `dim`, `embed_documents`, `embed_query`.

| Clase | Backend | Modelos |
|---|---|---|
| `LocalEmbedder` | sentence-transformers | e5-base (768), mpnet-multilingual (768), … |
| `VoyageEmbedder` | API | voyage-3 (1024) |
| `OpenAIEmbedder` | API | text-embedding-3-small (1536) |

`LocalEmbedder` soporta `passage_prefix` / `query_prefix` (e5). APIs: retry
`[1s, 4s, 16s]`.

### EmbeddingPipeline

Valida `dim == EMBEDDING_DIM`, batches con savepoints, idempotente
(`embedding IS NULL`). Extra `ml` requerido en host/imagen `serve`.

---

## RAG Layer (F5)

`femiscraper/rag/`:

- **`RAGFilters`**: `clasificacion`, `fuente`, `fecha_desde`/`hasta`; valida
  contra `CLASIFICACIONES_VALIDAS`.
- **`Retriever`**: `embed_query` → `repo.buscar_por_similitud` →
  `RetrievalResult` (`docs`, `duracion_ms`, `embedder_model`). `top_k ∈ [1,100]`.
- **`rag/eval/`**: set de evaluación YAML, baseline BM25, métricas (offline).

CLI: `search "query" [--top-k] [--fuente] [--clasificacion] [--fecha-*] [--output json|text]`.

---

## CLI Layer

`python -m femiscraper.main <cmd>`:

| Subcomando | Descripción |
|---|---|
| `scrape` | `--fuente <id>` o `--all` vía `ScraperRunner` |
| `stats` | Totales / oldest / newest por fuente |
| `sample` | DatasetSampler → CSV (`--n 48`, `--seed`, `--output`, `--fuente`) |
| `embed` | Embeddings pendientes (`--model`, `--batch-size`, `--include-unclassified`, `--dry-run`) |
| `search` | Retrieval semántico CLI |
| `mcp-serve` | Uvicorn FastMCP (`--host`, `--port`, `--model`) |
| `train` | Entrena clasificador TF-IDF+LR desde CSV |
| `classify` | Clasifica `sin_clasificar` con joblib |
| `extraer` | **Capa 2 LLM** — `tipo_caso` + UFEM sobre relevantes (`--dry-run`, `--limit`, `--force`, `--todas`) |
| `ingest` | `scrape → classify → embed → extraer` (`--retries`, `--backoff-base`, …) |

### `ingest` (`femiscraper/ingest.py`)

- Stages en secuencia; reintentos con backoff; no reintenta `KeyboardInterrupt`/`SystemExit`.
- `pg_try_advisory_lock` anti-solapamiento (exit 0 si skip por lock).
- `format_resumen` estable para grep en logs de cron.

---

## Deployment

Monolito modular — ADR: [`docs/adr/0001-monolito-modular.md`](docs/adr/0001-monolito-modular.md).

| Target Dockerfile | Deps | Subcomandos | Compose |
|---|---|---|---|
| `batch` | core (sin torch) | scrape, classify, sample, stats | `app` (profile `app`) |
| `serve` | core + extra `ml` + extra `llm` | embed, search, mcp-serve, **ingest (incl. `extraer` capa 2)** | `femiscraper-mcp`, `ingest-job` |
| `scheduler` | `docker:cli` + tzdata | crond | `scheduler` (profile `cron`) |

```bash
docker compose up -d postgres              # siempre
docker compose up -d femiscraper-mcp       # MCP :8001
docker compose --profile cron up -d scheduler
docker compose run --rm ingest-job         # una ingesta
```

> Las credenciales de Postgres (`POSTGRES_PASSWORD`, `DB_URL`) se leen de `.env`
> (el servicio `postgres` usa `env_file: .env` y `POSTGRES_PASSWORD:
> ${POSTGRES_PASSWORD}`). Los puertos de `postgres` y `femiscraper-mcp` están
> bindeados a `127.0.0.1`. Requisito: tener `.env` configurado (`cp
> .env.example .env`) antes del primer `docker compose up`.

### Scheduler → ingest-job

```mermaid
flowchart LR
    SCH[scheduler<br/>TZ=America/Argentina/Jujuy<br/>BusyBox crond]
    CRON[/scripts/crontab<br/>06:00 · 13:00 hora de Jujuy/]
    IJ["docker compose run --rm<br/>ingest-job"]
    PIP["ingest:<br/>scrape → classify → embed → extraer"]
    SCH --> CRON --> IJ --> PIP
```

BusyBox crond, tres restricciones que ya costaron una falla en produccion:

1. **El crontab tiene que ser de root.** crond descarta **en silencio** los
   archivos de `/etc/crontabs/` cuyo dueno no sea el usuario que los nombra. Un
   bind-mount trae el uid del host, asi que el compose lo monta en
   `/etc/crontab.src` y lo copia con `chown root:root` antes de `exec crond`.
   Editar `scripts/crontab` requiere `docker compose restart scheduler`.
2. **crond corre con `-d` (stderr), nunca `-l` (syslog).** No hay syslog en el
   contenedor: con `-l` los logs se pierden y el fallo se vuelve invisible.
3. Path absoluto en `scripts/crontab` (no soporta `VAR=` ni hereda `working_dir`
   de forma confiable) y `tzdata` obligatorio para que `TZ=` funcione en Alpine.

La ingesta automatica estuvo caida del 2026-08-08 al 2026-09-06 por (1), oculta
por (2). Analisis completo en [postmortem](docs/postmortem-scheduler-crond.md);
guard de regresion en `tests/test_scheduler_config.py`.

---

## Configuration

`femiscraper/config.py` (`.env`):

| Variable | Tipo | Default | Descripción |
|---|---|---|---|
| `DB_URL` | str | — | PostgreSQL (requerida) |
| `FECHA_LIMITE` | date | `2025-01-01` | Corte scraping |
| `LOG_LEVEL` | str | `INFO` | Logging |
| `DELAY_ARTICULO` | float | `2.0` | Delay entre artículos |
| `DELAY_PAGINA` | float | `3.0` | Delay entre páginas |
| `EMBEDDING_MODEL` | str | `intfloat/multilingual-e5-base` | Modelo default |
| `EMBEDDING_DIM` | int | `768` | Dim vector (alineada a migración) |
| `MCP_HOST` | str | `0.0.0.0` | Bind MCP |
| `MCP_PORT` | int | **8001** | Puerto MCP |
| `MCP_PATH` | str | `/mcp` | Path streamable HTTP |
| `VOYAGE_API_KEY` | SecretStr | None | Embeddings Voyage (opc.) |
| `OPENAI_API_KEY` | SecretStr | None | Embeddings OpenAI (opc.) |
| `LLM_MODEL` | str | `openai/deepseek-v4-flash` | Capa 2 — modelo LLM (`extraer`) |
| `LLM_BASE_URL` | str | `https://opencode.ai/zen/go/v1` | Capa 2 — proveedor OpenCode Go |
| `OPENCODE_GO_API_KEY` | SecretStr | None | Capa 2 — key LLM (gitignored) |
| `LLM_UMBRAL_CONFIANZA` | float | `0.6` | Capa 2 — piso de confianza para asignar `tipo_caso`; por debajo va a revisión manual |
| `LLM_TIMEOUT` | float | `120.0` | Capa 2 — corte por llamada al LLM (segundos) |
| `LLM_NUM_RETRIES` | int | `2` | Capa 2 — reintentos ante fallo transitorio del proveedor |

> `POSTGRES_PASSWORD` no es un setting de `config.py`: es la variable que
> `docker-compose.yml` pasa al contenedor `postgres` (leída desde `.env`). El
> `DB_URL` para el host usa la misma contraseña (`…://femiscraper:<pass>@localhost:5432/…`).

---

## Design Decisions

| Decisión | Motivo |
|---|---|
| Generators en `scrape()` | Memoria acotada en scrapers largos |
| Constructor injection | Tests con `delay=0`, `fecha_limite` inyectable |
| Repository pattern | Toda fase accede a DB solo vía `NoticiaRepository` |
| `guardar()` → tuple | Caller decide manejo de duplicados |
| PostgreSQL siempre | Dev/prod parity; JSONB, ENUMs, GIN, pgvector |
| Alembic desde el inicio | Schema evolucionable |
| Dedup por URL exacta | Múltiples artículos del mismo hecho se conservan |
| Nombres de víctimas expuestos | Contra-datos (D'Ignazio / Gómez 2023) |
| Sección policiales unificada | Criterio validado con co-directora |
| `ScraperRunner` threads | 10 scrapers I/O-bound sin asyncio |
| `DatasetSampler` n=48 | Piso clase minoritaria `tentativa` |
| Fuentes chicas = INFO | Comportamiento esperado |
| pgvector (no Chroma) | Un solo proceso de datos |
| HNSW en migración `0003` | Construir índice tras primer batch de embeds |
| Pipeline embed idempotente | `WHERE embedding IS NULL` |
| Clasificador sklearn liviano | Batch sin torch; torch solo en extra `ml` |
| MCP en :8001 | Evita choque con chatbot-api en :8000 |
| Monolito multi-stage Docker | Un lockfile; imágenes batch vs serve según peso ML |
| Advisory lock en ingest | Cron sin solapamiento de corridas |
| Capa 2 vía LLM (no ML estadístico) | 73 ejemplos insuficientes para entrenar 3 clases (0.683 < 0.90); DeepSeek V4 Flash trae el conocimiento del dominio y evalúa contra las doradas (F1 0.908) |
| Capa 2 como enriquecimiento, no compuerta | El RAG indexa por `clasificacion='relevante'`; `tipo_caso`/UFEM no gatean el acceso |
| `extraer` como stage final del ingest | La ingesta diaria sub-clasifica/enriquece lo nuevo sin intervención; degrada graceful sin key |
| `extra='ignore'` en Settings | El `.env` mezcla vars de docker (`POSTGRES_PASSWORD`) que la app no declara |
| Reverso de la capa 2 | `score_tipo_caso IS NOT NULL` identifica lo automático; borrable sin tocar las 73 manuales |

---

## External Dependencies

| Sistema | Propósito | Auth |
|---|---|---|
| 10 medios digitales de Jujuy | Scraping | Pública |
| PostgreSQL 16 + pgvector | Persistencia + ANN | `DB_URL` |
| Hugging Face (e5-base) | Pesos embedder local | Ninguna (cache `hf_cache`) |
| VoyageAI / OpenAI | Embeddings remotos (opc.) | API keys |
| OpenCode Go (DeepSeek V4 Flash) | Capa 2 — `tipo_caso` + UFEM | `OPENCODE_GO_API_KEY` (extra `llm`) |
| Clientes MCP (OpenCode, Claude, chatbot-sv) | Consumo de tools | Sin auth en server |

---

## Related docs

| Doc | Contenido |
|---|---|
| `docs/mcp-client-config.md` | Snippets OpenCode / Claude Desktop / Claude Code |
| `docs/mcp-chatbot-sv-conexion.md` | Red Docker, env, handshake, checklist chatbot |
| `docs/capa2-llm.md` | Evaluación de la capa 2 LLM (punto de decisión, métricas) |
| `docs/subclasificador-tipo-caso.md` | Resultado negativo del sub-clasificador ML (capa 2 previa) |
| `docs/adr/0001-monolito-modular.md` | Decisión de empaquetado |
| `openspec/specs/` | Contratos EARS por capability |
| `AGENTS.md` / `CLAUDE.md` / `README.md` | Guías de desarrollo, convenciones y setup diario |
