# Architecture — femiscraper

## Application Overview

**femiscraper** es un pipeline de scraping + almacenamiento + embeddings diseñado para extraer noticias de la sección _policiales_ de 10 medios digitales de Jujuy, normalizar los artículos, persistirlos en PostgreSQL con vectores semánticos y exponer un dataset reproducible para etiquetado manual. El corpus alimenta un sistema RAG con interfaz MCP (F5/F6).

El proyecto combina procesos batch (`scrape`, `embed`, `sample`) con un servicio HTTP opt-in: el servidor MCP expuesto por `mcp-serve`. El health endpoint `/health` existe solo para este servicio MCP local/demo.

**Versión:** 0.1.0
**Stack:** Python 3.13 · uv · PostgreSQL 16 · SQLAlchemy 2.0 · Alembic · Docker

---

## Technology Stack

| Componente | Tecnología | Versión |
|---|---|---|
| Lenguaje | Python | 3.13 |
| Gestor de paquetes | uv | (lockfile en uv.lock) |
| Base de datos | PostgreSQL | 16 Alpine |
| ORM | SQLAlchemy | ≥2.0.49 |
| Migraciones | Alembic | ≥1.18.4 |
| Scraping HTTP | requests | ≥2.33.1 |
| Parsing HTML | BeautifulSoup4 | ≥4.14.3 |
| Configuración | pydantic-settings | ≥2.13.1 |
| Logging | loguru | ≥0.7.3 |
| Fechas | python-dateutil, dateparser | ≥2.9 / ≥1.4 |
| Driver Postgres | psycopg[binary] | ≥3.3.3 |
| Vectores | pgvector + pgvector-sqlalchemy | ≥0.3 |
| Embeddings locales | sentence-transformers (extra opcional `ml`, ver [Deployment](#deployment)) | ≥5.5.1 |
| Tests | pytest + pytest-postgresql | ≥9.0 / ≥8.0 |
| Lint | ruff | ≥0.15 |
| Contenedores | Docker + docker-compose | — |

---

## MCP Server

`femiscraper/mcp_server/server.py` define un servidor `FastMCP("femiscraper")` expuesto como app ASGI con HTTP Streamable en `settings.MCP_PATH` (`/mcp` por default). El subcomando `mcp-serve` lo arranca con uvicorn y lee `MCP_HOST`, `MCP_PORT` y `EMBEDDING_MODEL` desde settings/env.

Tools expuestas:

- `buscar_noticias`: retrieval semántico sobre `Retriever`, con filtros por clasificación, fuente y rango de fechas.
- `consultar_caso`: fetch por ID y devuelve contenido completo + JSONB de entidades.
- `estadisticas`: agregados por clasificación, fuente y departamento.
- `listar_por_filtros`: búsqueda estructurada por metadatos sin embeddings.
- `buscar_texto`: búsqueda lexical exacta en título/contenido.

Flujo de request: cliente MCP → `POST /mcp/` → FastMCP valida argumentos → tool abre una sesión SQLAlchemy corta o usa el `Retriever` singleton → respuesta Pydantic con `url` y `fuente` para citation. El lifespan carga el `Retriever` una sola vez para no reinstanciar el embedder por request. `GET /health` responde `200 {"status":"ok"}` cuando el retriever está listo y `503 {"status":"starting"}` durante startup.

Deployment local: `docker compose up femiscraper-mcp` construye la misma imagen del proyecto, espera Postgres healthy, expone `8000:8000` y usa `/health` como healthcheck. No hay auth/rate limiting; para demos locales se recomienda bind a `127.0.0.1`.

---

## Project Structure

```
femiscraper/
├── femiscraper/
│   ├── main.py            # CLI: subcomandos scrape, stats, sample, embed, search, mcp-serve, train, classify, ingest
│   ├── config.py          # Settings via pydantic-settings
│   ├── ingest.py          # IngestPipeline, StageResult, IngestStats, advisory_lock, format_resumen
│   ├── scrapers/
│   │   ├── base.py        # BaseScraper (ABC) + RawArticle dataclass
│   │   ├── runner.py      # ScraperRunner + ScrapeStats (ejecución paralela)
│   │   ├── eltribuno.py · somosjujuy.py · jujuyalmomento.py
│   │   ├── elsubmarino.py · pregon.py · todojujuy.py
│   │   ├── quepasajujuy.py · jujuynoticias.py
│   │   ├── portaldelnorte.py · jujuyaldia.py
│   │   └── __init__.py
│   ├── pipeline/
│   │   ├── cleaner.py     # clean_text(): normaliza whitespace, quita boilerplate
│   │   └── normalizer.py  # normalize_date(): parser de fechas multi-formato
│   ├── dataset/
│   │   └── sampler.py     # DatasetSampler, FuenteStats, SampleResult
│   ├── embeddings/
│   │   ├── embedder.py    # Embedder ABC (name, dim, embed_documents, embed_query)
│   │   ├── local.py       # LocalEmbedder (sentence-transformers, prefijos opcionales)
│   │   ├── voyage.py      # VoyageEmbedder (VoyageAI API, retry con backoff)
│   │   ├── openai.py      # OpenAIEmbedder (OpenAI API, dimensiones Matryoshka)
│   │   └── pipeline.py    # EmbeddingPipeline + PipelineStats
│   ├── mcp_server/        # FastMCP HTTP Streamable + tools para agentes MCP
│   └── storage/
│       ├── db.py          # SQLAlchemy engine + SessionLocal
│       ├── models.py      # Noticia ORM model
│       ├── repository.py  # NoticiaRepository + GuardarResult enum
│       └── schemas.py     # Pydantic schemas para JSONB
├── alembic/
│   ├── env.py             # Lee DB_URL desde settings (no alembic.ini)
│   └── versions/
│       ├── 0001_initial.py
│       ├── 0002_pgvector.py   # columna embedding vector(768) + métodos repo
│       └── 0003_hnsw_index.py # índice HNSW coseno — aplicar después del primer embed
├── tests/
│   ├── conftest.py        # Fixtures: db_session (rollback), make_raw_article
│   ├── scrapers/          # Tests por scraper con fixtures HTML
│   ├── pipeline/          # Tests de cleaner y normalizer
│   ├── dataset/           # Tests de DatasetSampler contra Postgres
│   ├── storage/           # Tests de repositorio contra Postgres
│   ├── embeddings/        # Tests de Embedder ABC, implementaciones y pipeline
│   ├── classifier/        # Tests de Predictor, Trainer y classify_pending (batch.py)
│   ├── test_cli_embed.py  # Tests del subcomando embed
│   ├── test_ingest.py     # Tests de IngestPipeline, advisory_lock (integration), format_resumen
│   ├── test_cli_ingest.py # Tests del subcomando ingest
│   └── fixtures/html/     # Snapshots HTML por fuente
├── scripts/
│   └── validate_sources.py  # Validación standalone de fuentes
├── openspec/
│   ├── specs/             # scraping, storage, cli, dataset-sampling, embeddings, ...
│   ├── references/        # crashscraper-patterns.md
│   └── changes/           # Changes activos y archivados
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
└── .env.example
```

---

## Scraper Layer

### RawArticle (dataclass)

Estructura de transferencia entre scrapers y storage:

```python
@dataclass
class RawArticle:
    url: str
    titulo: str
    contenido: str        # Texto plano extraído
    contenido_crudo: str  # HTML original del cuerpo
    fecha: date
    fuente: str           # ID canónico del medio
```

### BaseScraper (ABC)

Clase base abstracta en `femiscraper/scrapers/base.py`:

- **Constructor**: `fecha_limite`, `delay_articulo`, `delay_pagina`, `user_agent`, `timeout`
- **Abstract property**: `fuente` — ID canónico (e.g. `"eltribuno"`)
- **Abstract method**: `scrape(repo=None) -> Iterator[RawArticle]` — generator, nunca lista
- **`_get(url)`**: HTTP GET con retry backoff `[5s, 15s, 45s]` + jitter; aplica `delay_articulo` automáticamente
- Todos los scrapers fijan `session.verify = False` — los medios usan certs auto-firmados o cadena inválida

### Scrapers implementados (10/10)

| Scraper | Fuente | Estrategia | Detalles |
|---|---|---|---|
| `ElTribunoScraper` | eltribuno | HTML paginado | Fecha desde URL `/YYYY/MM/DD/`; detecta paginación cíclica |
| `SomosJujuyScraper` | somosjujuy | HTML paginado | Fecha en JSON-LD |
| `JujuyAlMomentoScraper` | jujuyalmomento | HTML paginado | Fecha en JSON-LD |
| `ElSubmarinoScraper` | elsubmarino | HTML paginado, **2 tags** | `femicidio` + `violencia-de-genero`; dedupe entre tags |
| `PregonScraper` | pregon | AJAX (`CalledConsultasExternas.php`) | Headers `X-Requested-With`; IDs pueden ser negativos |
| `TodoJujuyScraper` | todojujuy | HTML paginado | Fecha en texto español |
| `QuePasaJujuyScraper` | quepasajujuy | `?page=N` | Fecha en texto español abreviado |
| `JujuyNoticiasScraper` | jujuynoticias | **WP REST API** | `/wp-json/wp/v2/posts?search=policial` |
| `PortalDelNorteScraper` | portaldelnorte | HTML paginado | Dominio: `portaldelnortejujuy.com.ar`; fecha desde URL |
| `JujuyAlDiaScraper` | jujuyaldia | **WP REST API** | Categoría policiales id=6; 100 posts/request con contenido embebido |

Patrones HTML documentados en `openspec/references/crashscraper-patterns.md`.

### Comportamiento canónico del scraper

1. Fetch listado de policiales (paginado o vía API)
2. Extraer URLs y fechas de los artículos del listado
3. Para cada URL:
   - Si `fecha < fecha_limite` → `return` (detiene paginación)
   - Si `repo.existe(url)` → `continue` (dedup antes del GET)
   - Fetch HTML del artículo si la estrategia lo requiere
   - `yield _parsear_articulo(url, html, fecha)`
4. Si página sin artículos → `break`

### ScraperRunner

`femiscraper/scrapers/runner.py` orquesta la ejecución de múltiples scrapers en paralelo:

- `ThreadPoolExecutor` con `max_workers = len(scrapers)` por default
- Cada scraper corre en su propia sesión SQLAlchemy (factory inyectada)
- Retorna `list[ScrapeStats]` con `guardadas`, `duplicadas`, `invalidas` por fuente
- Maneja excepciones por scraper sin abortar los demás

---

## Pipeline Layer

`femiscraper/pipeline/` provee utilidades de normalización usadas por los scrapers:

- **`cleaner.clean_text(html_or_text)`** — extrae texto plano, normaliza whitespace, quita boilerplate de pies de artículo
- **`normalizer.normalize_date(raw)`** — parser de fechas multi-formato (español, ISO, formatos de WordPress, etc.)

---

## Storage Layer

### Conexión (`femiscraper/storage/db.py`)

```python
engine = create_engine(
    settings.DB_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
```

PostgreSQL siempre, incluso en desarrollo. No se usa SQLite.

### Modelo Noticia (32 columnas)

Tabla `noticias` en PostgreSQL 16:

**Identidad (F2)**
| Columna | Tipo | Notas |
|---|---|---|
| `id` | BIGSERIAL | PK |
| `url` | VARCHAR(512) | UNIQUE — deduplicación por URL exacta |
| `fuente` | VARCHAR(100) | ID canónico del medio |

**Contenido (F2)**
| Columna | Tipo | Notas |
|---|---|---|
| `titulo` | VARCHAR(512) | |
| `contenido` | TEXT | Texto plano de párrafos |
| `contenido_crudo` | TEXT | HTML del `<article>` |
| `fecha` | DATE | Fecha de publicación |
| `fecha_scraping` | TIMESTAMPTZ | Default: now() |

**Clasificación (F3)**
| Columna | Tipo | Notas |
|---|---|---|
| `clasificacion` | ENUM | `femicidio`, `tentativa`, `irrelevante`, `sin_clasificar` |
| `score_clasificacion` | FLOAT | Confianza del clasificador, nullable |

**Entidades NER (F3)**
| Columna | Tipo |
|---|---|
| `victimas` | JSONB (nullable) |
| `agresores` | JSONB (nullable) |
| `lugares` | JSONB (nullable) |

**Contexto femicida UFEM (F3)**
| Columna | Tipo |
|---|---|
| `contexto_femicida` | ENUM (`intimo_familiar`, `sexual`, `criminalidad_organizada`, `travesticidio`, `otro`, `sin_clasificar`) |
| `vinculo` | VARCHAR (nullable) |
| `modalidad` | VARCHAR (nullable) |
| `lugar_tipo` | VARCHAR (nullable) |
| `departamento` | VARCHAR (nullable) |
| `municipio` | VARCHAR (nullable) |
| `denuncias_previas` | BOOLEAN (nullable) |
| `estado_judicial` | ENUM (`en_investigacion`, `imputado`, `procesado`, `condenado`, `sobreseido`, `sin_dato`) |

**Interseccionalidad (F3)**

`victima_menor`, `victima_adulta_mayor`, `victima_trans`, `victima_migrante`, `victima_pueblo_orig`, `victima_discapacidad` — todos BOOLEAN nullable.

**Embeddings (F4)**
| Columna | Tipo | Notas |
|---|---|---|
| `embedding` | `vector(EMBEDDING_DIM)` (nullable) | pgvector; dim configurable vía settings |
| `embedding_model` | VARCHAR(100) (nullable) | Nombre del modelo usado, e.g. `intfloat/multilingual-e5-base` |
| `embedding_at` | TIMESTAMPTZ (nullable) | Timestamp de generación del embedding |

**Índices**
- `idx_fecha`, `idx_clasificacion`, `idx_fuente`, `idx_departamento`
- `idx_victimas_gin` (GIN sobre JSONB)
- `idx_noticias_embedding_hnsw` (HNSW, `vector_cosine_ops`, m=16, ef_construction=64) — migración `0003`, aplicar manualmente después del primer batch de embeddings

### Repository (`NoticiaRepository`)

Métodos agrupados por fase del pipeline:

| Método | Fase | Descripción |
|---|---|---|
| `existe(url)` | F2 | Verifica si URL ya está en DB |
| `guardar(raw)` | F2 | Persiste artículo; retorna `(GuardarResult, Noticia \| None)` |
| `sin_clasificar()` | F3 | Iterator de noticias sin clasificar |
| `actualizar_clasificacion(...)` | F3 | Actualiza clasificación + score |
| `actualizar_entidades(...)` | F3 | Actualiza victimas/agresores/lugares (JSONB) |
| `actualizar_contexto_ufem(...)` | F3 | Actualiza contexto UFEM completo |
| `contar_por_fuente(fuente)` | F3 | Total de artículos almacenados por fuente |
| `muestrear_fuente(fuente, n, seed)` | F3 | Hasta `n` artículos aleatorios reproducibles por seed |
| `pendientes_de_embedding(include_unclassified)` | F4 | Iterator de noticias con `embedding IS NULL`; filtra `femicidio`+`tentativa` por default |
| `guardar_embedding(id, vector, model)` | F4 | Persiste vector, modelo y timestamp; valida dim contra `EMBEDDING_DIM` |
| `buscar_por_similitud(query_vec, top_k, filtros)` | F4/F5 | ANN con distancia coseno vía índice HNSW |
| `por_fuente(fuente)` | F5/F6 | Filtro por medio |
| `por_departamento(dep)` | F5/F6 | Filtro por departamento |
| `por_rango_fechas(desde, hasta)` | F5/F6 | Filtro temporal |
| `femicidios_confirmados()` | F5/F6 | Solo clasificacion ∈ {femicidio, tentativa} |
| `buscar_texto(query)` | F5/F6 | Búsqueda textual simple |

`GuardarResult` enum: `GUARDADA`, `DUPLICADA`, `INVALIDA`

### Migraciones

Gestionadas con Alembic. `alembic/env.py` lee `DB_URL` desde `femiscraper.config.settings`.
Nunca usar `Base.metadata.create_all()` — siempre `alembic upgrade head`.

---

## Dataset Layer

`femiscraper/dataset/sampler.py` genera CSV reproducibles para etiquetado manual del gold standard de F3.

### Dataclasses

```python
@dataclass
class FuenteStats:
    fuente: str
    disponibles: int   # total en BD
    muestreados: int   # incluidos en el sample
    todas: bool        # True si muestreados < n_solicitado

@dataclass
class SampleResult:
    total: int
    por_fuente: list[FuenteStats]
    fuentes_chicas: list[str]  # nombres de fuentes con disponibles < n
```

### DatasetSampler

- `__init__(repository, n=48, seed=42)` — recibe `NoticiaRepository`, nunca queries SQLAlchemy directas
- `sample(fuente=None) -> list[Noticia]` — itera todas las fuentes o filtra a una
- `export_csv(noticias, output) -> SampleResult` — CSV con UTF-8 BOM, columnas `id,fuente,fecha,url,titulo,contenido,etiqueta,notas`, ordenado por fuente y fecha DESC, contenido truncado a 1000 chars

### Estrategia adaptativa

- Si una fuente tiene `count >= n` → toma `n` artículos aleatorios
- Si `count < n` → toma todos los disponibles y marca la fuente como "chica"
- Las fuentes chicas son **INFO**, no warning: tomar todo lo disponible es comportamiento esperado, no anomalía

---

## Embeddings Layer

`femiscraper/embeddings/` implementa el subsistema de vectores semánticos de F4.

### Embedder ABC

Interfaz uniforme en `embedder.py`:
- `name: str` — identificador completo del modelo (persistido en `embedding_model`)
- `dim: int` — dimensión del vector de salida
- `embed_documents(texts) -> list[list[float]]` — retorna lista vacía para input vacío sin invocar el modelo
- `embed_query(query) -> list[float]`

### Implementaciones

| Clase | Módulo | Backend | Modelos soportados |
|---|---|---|---|
| `LocalEmbedder` | `local.py` | sentence-transformers | `intfloat/multilingual-e5-base` (768), `paraphrase-multilingual-mpnet-base-v2` (768), `sentence_similarity_spanish_es` (768) |
| `VoyageEmbedder` | `voyage.py` | VoyageAI API | `voyage-3` (1024) |
| `OpenAIEmbedder` | `openai.py` | OpenAI API | `text-embedding-3-small` (1536) |

`LocalEmbedder` acepta `passage_prefix` y `query_prefix` opcionales (necesarios para `intfloat/multilingual-e5-base`). `VoyageEmbedder` y `OpenAIEmbedder` implementan retry con backoff exponencial `[1s, 4s, 16s]`.

### EmbeddingPipeline

`pipeline.py` orquesta la generación de embeddings en batch:

```python
pipeline = EmbeddingPipeline(embedder, repo, batch_size=32)
stats = pipeline.run(include_unclassified=False)
# → PipelineStats(procesadas, fallidas, skipped, duracion_seg, modelo)
```

- Valida `embedder.dim == settings.EMBEDDING_DIM` antes del primer batch — falla rápido si hay mismatch
- Usa savepoints (`begin_nested`) para fallas individuales de persistencia sin abortar el run
- Fallas del embedder (rate limit, timeout) abortan el run con stats parciales
- Idempotente: `pendientes_de_embedding()` filtra `WHERE embedding IS NULL`

---

## CLI Layer

`femiscraper/main.py` expone, entre otros, estos subcomandos vía argparse:

| Subcomando | Función | Descripción |
|---|---|---|
| `scrape` | `cmd_scrape` | Ejecuta uno (`--fuente <id>`) o todos los scrapers (`--all`) vía `ScraperRunner` |
| `stats` | `cmd_stats` | Tabla por fuente con total, oldest, newest |
| `sample` | `cmd_sample` | Invoca `DatasetSampler` y exporta CSV (`--n 48` default, `--seed`, `--output`, `--fuente`) |
| `embed` | `cmd_embed` | Genera embeddings con `--model`, `--batch-size` (32), `--include-unclassified`, `--dry-run` |
| `ingest` | `cmd_ingest` | Orquesta `scrape → classify → embed` vía `IngestPipeline` (ver abajo) |

El subcomando `embed` selecciona el embedder via `--model` (o `settings.EMBEDDING_MODEL`). Modelos no reconocidos terminan con código no-cero listando los soportados. `--dry-run` imprime el conteo de pendientes sin llamar al embedder.

### `ingest` — orquestador scrape → classify → embed (`femiscraper/ingest.py`)

Automatiza las tres invocaciones manuales encadenadas para correr desde cron (ver `add-ingest-scheduler`). Componentes:

- **`IngestPipeline`**: ejecuta los stages en secuencia estricta; si uno agota reintentos, los siguientes no corren. Cada stage se reintenta hasta `--retries` veces (default 1) con backoff exponencial `backoff_base * 2^(n-1)` (`sleep` inyectable para tests). Solo se reintenta ante `Exception` — no ante `KeyboardInterrupt`/`SystemExit`.
- **`advisory_lock(engine)`**: `pg_try_advisory_lock` session-level (key `INGEST_LOCK_KEY`) en una conexión dedicada que vive lo que dura el pipeline. Si otra ingesta está corriendo, la nueva loguea y termina con `skipped=True` sin ejecutar stages — exit 0 (no es una falla operativa). El lock se libera al cerrar la conexión, incluso si el proceso muere.
- **`classify_pending(session, model_path, batch_size)`** (`femiscraper/classifier/batch.py`): lógica batch extraída de `cmd_classify`; ambos la comparten.
- **`format_resumen(stats)`**: resumen estable para grep en logs de cron — una línea por stage (estado, intentos, counts, duración) y una línea `TOTAL:` con `ok`/`FALLO`.

Flags: `--retries` (default 1), `--backoff-base` (default 30.0s), `--model` (embedder del stage embed), `--batch-size` (batch del stage classify, default 256), `--classifier-model` (default `models/classifier.joblib`). Exit code 0 si el pipeline completó o hizo skip por lock; 1 si un stage agotó reintentos.

---

## Deployment

Monolito modular: un único codebase/`pyproject.toml`/`uv.lock`, `Dockerfile` multi-stage con dos targets de build. Decisión y alternativas descartadas documentadas en [`docs/adr/0001-monolito-modular.md`](docs/adr/0001-monolito-modular.md).

| Target | Instala | Subcomandos que corre | Servicio compose |
|---|---|---|---|
| `batch` | Core deps, sin extra `ml` | `scrape`, `classify`, `sample`, `stats` | `app` |
| `serve` | Core deps + extra `ml` (`sentence-transformers`) | `embed`, `search`, `mcp-serve`, `ingest` | `femiscraper-mcp`, `ingest-job` |

`sentence-transformers` es el único extra opcional (`[project.optional-dependencies] ml`) — es la única dependencia que arrastra peso significativo (PyTorch). `scikit-learn` (usado por `classify`) y `mcp`/`uvicorn` quedan en core: son livianos o los usa el camino batch.

`_make_local_embedder()` en `main.py` hace el import de `sentence_transformers` de forma lazy (dentro de la función, no a nivel de módulo) y captura `ImportError` para emitir un mensaje accionable (`uv sync --extra ml`) en vez de propagar el traceback crudo cuando el extra no está instalado. `mcp-serve` y `search` llegan al mismo guard vía `_build_retriever()`, que usa la misma factory.

```bash
docker build --target batch -t femiscraper:batch .
docker build --target serve -t femiscraper:serve .
docker compose build   # construye ambos con su target declarado en docker-compose.yml
```

El target `serve` también copia `models/` a la imagen (`COPY models ./models`) — el stage `classify` de `ingest` necesita `models/classifier.joblib` empaquetado, ya que `ingest-job` corre sin bind mounts de código (ver abajo). El `.joblib` no está versionado en git (ver [ADR 0001](docs/adr/0001-monolito-modular.md) y `add-classifier`); hay que entrenarlo localmente (`uv run python -m femiscraper train`) antes de un `docker compose build` que vaya a correr `ingest`.

### Ingesta programada (scheduler → ingest-job)

Dos servicios adicionales en `docker-compose.yml`, documentados en el change `add-ingest-scheduler` ([specs/deployment](openspec/specs/deployment/spec.md), [ADR 0001](docs/adr/0001-monolito-modular.md)):

```
scheduler (docker:cli + tzdata, profile "cron", TZ=America/Argentina/Jujuy)
  │  crond -f  lee scripts/crontab (montado en /etc/crontabs/root:ro)
  │  06:00 y 13:00 hora de Jujuy
  ▼
docker compose run --rm ingest-job   ← invocado por crond usando el socket de Docker montado
  │  imagen serve, sin bind mounts, profile "jobs" (efímero)
  ▼
python -m femiscraper.main ingest
  scrape → classify → embed          ← IngestPipeline con advisory lock anti-solapamiento
  │
  ▼
Postgres (noticias) — mismo destino que la ingesta manual
```

- **`ingest-job`**: mismo target `serve` que `femiscraper-mcp`, pero sin bind mounts de código (corre el código de la imagen, no el working tree) y sin puertos — es un proceso efímero (`docker compose run`, nunca `up`).
- **`scheduler`**: imagen `docker:cli` con `tzdata` agregado (Alpine no lo trae por default — sin él, `TZ=` no tiene efecto y crond corre en UTC). Monta el socket de Docker y el proyecto en el mismo path absoluto que el host, para que `docker compose run` invocado desde adentro se adhiera al stack ya levantado en vez de crear uno paralelo.
- **BusyBox `crond`** no soporta asignaciones `VAR=valor` dentro del crontab (a diferencia de vixie-cron) ni hereda el `working_dir` del contenedor para los jobs — por eso `scripts/crontab` usa `cd <path absoluto> && docker compose run ...` con el path inlineado en cada línea, en vez de una variable `PROJECT_DIR=` compartida.
- Ninguno de los dos servicios se levanta con `docker compose up -d` sin profile — `ingest-job` requiere `run --rm` explícito y `scheduler` requiere `--profile cron`.

---

## Configuration

`femiscraper/config.py` via `pydantic-settings` (lee `.env`):

| Variable | Tipo | Default | Descripción |
|---|---|---|---|
| `DB_URL` | str | — | URL de conexión PostgreSQL (requerida) |
| `FECHA_LIMITE` | date | `2025-01-01` | Corte temporal para scraping |
| `LOG_LEVEL` | str | `INFO` | Nivel de logging |
| `DELAY_ARTICULO` | float | `2.0` | Segundos entre artículos |
| `DELAY_PAGINA` | float | `3.0` | Segundos entre páginas del listado |
| `EMBEDDING_MODEL` | str | `intfloat/multilingual-e5-base` | Modelo default para `embed` |
| `EMBEDDING_DIM` | int | `768` | Dimensión del vector; debe coincidir con la migración Alembic |
| `VOYAGE_API_KEY` | SecretStr | None | API key de VoyageAI (opcional) |
| `OPENAI_API_KEY` | SecretStr | None | API key de OpenAI (opcional) |

---

## Design Decisions

| Decisión | Motivo |
|---|---|
| Generators en `scrape()` | No acumula artículos en memoria; soporta scrapers con cientos de páginas |
| Constructor injection en scrapers | Testabilidad: `delay=0` en tests, `fecha_limite` inyectable por prueba |
| Repository pattern | Desacopla lógica de negocio de SQLAlchemy; toda fase del pipeline accede a la DB solo vía `NoticiaRepository` |
| `guardar()` retorna tuple explícita | Evita excepciones silenciosas; el caller decide cómo manejar duplicados |
| PostgreSQL siempre (no SQLite) | Dev/prod parity; GIN indexes, JSONB y ENUMs nativos de PG |
| Alembic desde el inicio | Schema evolucionable sin pérdida de datos |
| Dedup por URL exacta | Un hecho puede generar múltiples artículos; todos se preservan |
| Nombres de víctimas expuestos | Principio contra-datos (D'Ignazio / Gómez 2023 p.69) |
| Sección policiales para todos los medios | Criterio unificado; validado por co-directora |
| `ScraperRunner` con ThreadPoolExecutor | Paraleliza 10 scrapers I/O-bound sin complicaciones de asyncio |
| `DatasetSampler` default `n=48` | Piso de ~40 ejemplos de la clase minoritaria `tentativa` para fine-tuning de BERT |
| Fuentes chicas como INFO, no WARNING | Tomar todo cuando hay menos de N es comportamiento esperado, no anomalía |
| pgvector en vez de Chroma | Dev/prod parity; mismo Postgres que ya existe; no añade otro proceso |
| `EMBEDDING_DIM` en settings, no hardcodeado | Cambiar de modelo implica cambiar la constante + generar migración Alembic ALTER COLUMN |
| Validación de dim al inicio de `run()` | Falla antes del primer batch para no gastar llamadas a la API si hay mismatch |
| HNSW como migración separada (`0003`) | Se construye más rápido sobre datos existentes — aplicar manualmente después del primer embed real |
| Savepoints para fallas individuales | Un vector inválido no aborta la sesión SQLAlchemy ni el resto del batch |
| Pipeline idempotente por `WHERE embedding IS NULL` | Re-correr el comando solo procesa lo que falta; no necesita tabla de progreso |
| `embed_documents([])` retorna `[]` sin invocar modelo | Evita round-trips de red/GPU por batches vacíos al final del iterator |

---

## External Dependencies

| Sistema externo | Propósito | Autenticación |
|---|---|---|
| 10 medios digitales de Jujuy | Fuentes de scraping | Ninguna (acceso público) |
| PostgreSQL 16 + pgvector | Persistencia y búsqueda vectorial | DB_URL con usuario/contraseña |
| VoyageAI API | Embeddings remotos (opcional) | `VOYAGE_API_KEY` |
| OpenAI API | Embeddings remotos (opcional) | `OPENAI_API_KEY` |

VoyageAI y OpenAI son opcionales — el pipeline funciona completamente con modelos locales vía sentence-transformers.
