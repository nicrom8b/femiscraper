# Arquitectura — femiscraper

> **Última verificación:** 2026-10-21, contra el código del commit `bbb3b12` y el corpus de la
> base de producción. Las imágenes Docker se reconstruyeron; los contenedores en ejecución se
> recrean recién al desplegar. Los números de corpus son una foto de ese día (consultas `SELECT`
> sobre la base de producción); los resultados de evaluación citan su documento de origen.
>
> **Actualización 2026-11-14:** el índice semántico pasó a guardar la nota completa en fragmentos
> (cambio `indexar-notas-fragmentadas`). Están al día con ese cambio las secciones 6, 8, 10, 11 y
> 12.3; el resto conserva la foto del 2026-10-21.

---

## 1. Visión general

**femiscraper** es el backend del Trabajo Final de Ingeniería Informática (UNJu) *Sistema RAG+MCP
para extracción de noticias sobre femicidios en Jujuy*. Construye y mantiene un corpus de
**contra-datos** (D'Ignazio y Klein; Gómez, 2023) a partir de la sección policiales de 10 medios
digitales jujeños, y lo expone a agentes conversacionales mediante el protocolo MCP.

El sistema hace cuatro cosas, en este orden:

1. **Scraping** de los 10 medios, con deduplicación por URL.
2. **Clasificación en dos capas:** una compuerta binaria barata (TF-IDF + regresión logística) y
   un LLM (DeepSeek V4.1 Flash vía OpenCode Go; V4 Flash hasta fines de octubre de 2026) que sub-clasifica el tipo de caso, extrae los campos
   UFEM y actúa como segundo filtro.
3. **Indexado semántico** de las noticias relevantes con `intfloat/multilingual-e5-base` en
   PostgreSQL + pgvector.
4. **Servicio MCP** (FastMCP, HTTP Streamable) con 5 tools de consulta. El consumidor en producción
   es el chatbot **Siempre Vivas**, que hace la generación (la "G" del RAG) con su propio LLM.

```mermaid
flowchart LR
    subgraph medios["10 medios digitales de Jujuy (sección policiales)"]
        M[(HTML / AJAX / WP REST)]
    end

    subgraph ingest["ingest — 2×/día (06:00 y 13:00, hora de Jujuy)"]
        S["1. scrape<br/>10 scrapers en paralelo"]
        C1["2. classify — capa 1<br/>TF-IDF + LR, umbral 0,45<br/>relevante / irrelevante"]
        E["3. embed<br/>multilingual-e5-base (768)<br/>solo relevantes"]
        C2["4. extraer — capa 2<br/>DeepSeek V4.1 Flash<br/>tipo_caso + UFEM"]
    end

    DB[("PostgreSQL 16 + pgvector<br/>tabla noticias<br/>índice HNSW coseno")]

    subgraph serve["femiscraper-mcp :8001"]
        R[Retriever]
        T["5 tools MCP"]
    end

    CB["chatbot Siempre Vivas<br/>(genera la respuesta)"]

    M --> S --> DB
    DB --> C1 --> DB
    DB --> E --> DB
    DB --> C2
    C2 -->|"femicidio / tentativa / contexto<br/>+ campos UFEM"| DB
    C2 -->|"no_aplica: pasa a irrelevante<br/>y se borra el embedding"| DB
    DB --> R --> T --> CB
    DB --> T
```

**Roles de las dos capas** (decisión de dirección, 2026-08-30):

- **Capa 1 (`classify`) es la compuerta del índice.** Solo lo `relevante` se embebe
  (`NoticiaRepository.pendientes_de_embedding` filtra `clasificacion = 'relevante'`). Lo que la capa
  1 descarta no se vuelve a mirar.
- **Capa 2 (`extraer`) enriquece y corrige.** Asigna `tipo_caso` y campos UFEM sobre las
  relevantes, y cuando decide `no_aplica` degrada la noticia a `irrelevante` y la saca del índice
  (borra sus fragmentos y su estado de indexado, `NoticiaRepository.quitar_del_indice`). Una noticia relevante está en el índice tenga o no `tipo_caso`.

### Estado del corpus (2026-10-21, producción)

| Medida | Valor | Fuente |
|---|---:|---|
| Noticias totales | 19.651 | `SELECT count(*) FROM noticias` |
| `relevante` | 2.417 | ídem, por `clasificacion` |
| `irrelevante` | 17.234 (incluye 990 rechazos `no_aplica` de la capa 2) | ídem |
| `sin_clasificar` | 0 | ídem |
| Con embedding (índice RAG) | 2.417 (todas `relevante`) | `embedding IS NOT NULL` |
| Procesadas por la capa 2 (`llm_model` no nulo) | 3.334 | ídem |
| Etiquetadas a mano en capa 2 (set dorado) | 73 | `llm_model IS NULL AND tipo_caso IS NOT NULL` |
| Marcadas para revisión (`requiere_revision`) | 276 (55 sin `tipo_caso`) | ídem |
| Rango de `fecha` | 2021-01-01 → 2026-10-21 | `min/max(fecha)` |
| Versión de schema | Alembic `0008` | `alembic_version` |
| Tamaño de la tabla | 149 MB | `pg_total_relation_size` |

> [!important] Notas no son casos
> Por decisión de la co-directora (sesión B1, 2026-10-12), el informe **no publica conteos de
> femicidios**. Un conteo de filas con `tipo_caso = 'femicidio'` cuenta **notas periodísticas**, no
> casos: un mismo hecho puede tener decenas de notas (ver `docs/capa2-llm.md` § "El conteo de casos
> requiere resolución de entidades" y la propuesta `openspec/changes/add-caso-entity`). Por eso este
> documento no desagrega el corpus por `tipo_caso`.

Noticias por medio (producción, 2026-10-21, tras el backfill a 2021):

| Fuente (`fuente`) | Noticias | Fecha más antigua | Fecha más reciente |
|---|---:|---|---|
| `somosjujuy` | 7.492 | 2021-01-01 | 2026-10-16 |
| `jujuyaldia` | 4.904 | 2021-01-01 | 2026-10-17 |
| `todojujuy` | 3.322 | 2021-01-01 | 2026-10-18 |
| `pregon` | 1.012 | 2025-06-01 | 2026-10-15 |
| `eltribuno` | 742 | 2026-03-09 | 2026-10-19 |
| `jujuyalmomento` | 661 | 2026-05-06 | 2026-10-18 |
| `quepasajujuy` | 579 | 2026-05-02 | 2026-10-18 |
| `elsubmarino` | 536 | 2021-01-03 | 2026-10-17 |
| `portaldelnorte` | 158 | 2023-08-23 | 2026-10-14 |
| `jujuynoticias` | 141 | 2021-10-29 | 2026-10-01 |

El backfill histórico de 2026-10-16/17 llevó el corpus de 5.247 a 19.651 noticias
(14.404 nuevas). Cinco medios alcanzan 2021 (`somosjujuy`, `jujuyaldia`,
`todojujuy`, `elsubmarino`, `jujuynoticias`); `pregon` se estanca en 2025-06 por
rate limiting del AJAX y `portaldelnorte` no archiva antes de 2023-08. `eltribuno`,
`jujuyalmomento` y `quepasajujuy` solo exponen cobertura reciente por restricción
del medio (ver `docs/sondeo-historico-2020-2026-05-17.md`).

---

## 2. Stack tecnológico

Versiones mínimas declaradas en `pyproject.toml` (las exactas están en `uv.lock`).

| Componente | Tecnología | Versión |
|---|---|---|
| Lenguaje | Python | 3.13 (`.python-version`) |
| Gestor de paquetes | uv | lockfile `uv.lock` |
| Base de datos | PostgreSQL + pgvector | imagen `pgvector/pgvector:pg16`; en producción PostgreSQL 16.14 y extensión `vector` 0.8.2 |
| ORM / migraciones | SQLAlchemy / Alembic | ≥ 2.0.49 / ≥ 1.18.4 |
| Driver | psycopg[binary] | ≥ 3.3.3 |
| Scraping | requests + BeautifulSoup4 | ≥ 2.33.1 / ≥ 4.14.3 |
| Fechas | python-dateutil, dateparser | ≥ 2.9 / ≥ 1.4 |
| Configuración | pydantic-settings | ≥ 2.13.1 |
| Capa 1 | scikit-learn (TF-IDF + LogisticRegression) | ≥ 1.6 |
| Embeddings locales | sentence-transformers (extra `ml`) | ≥ 5.5.1 |
| Capa 2 | litellm + tenacity (extra `llm`) | ≥ 1.70 / ≥ 9.0 |
| BM25 (evaluación) | rank-bm25 | ≥ 0.2.2 |
| Servidor MCP | mcp[cli] (FastMCP) + uvicorn | ≥ 1.27.2 / ≥ 0.48 |
| Tests | pytest, pytest-postgresql, responses | ≥ 9.0.3 / ≥ 8.0 / ≥ 0.26 |
| Lint | ruff | ≥ 0.15.11 |
| Contenedores | Docker + Docker Compose | en Mordor: Docker 29.7.2, Compose v5.4.0 |

Extras opcionales: `ml` (embeddings), `llm` (capa 2), `eval` (jupyter, pandas, clientes OpenAI y
Voyage para evaluaciones exploratorias).

---

## 3. Estructura del repositorio y módulos

```
femiscraper/
├── main.py              CLI (argparse): 11 subcomandos — ver §10
├── config.py            Settings (pydantic-settings, lee .env)
├── ingest.py            IngestPipeline, advisory_lock, format_resumen
├── scrapers/            BaseScraper (ABC) + 10 scrapers + ScraperRunner (threads)
├── pipeline/            cleaner.clean_text, normalizer.normalize_date
├── storage/             db (engine/SessionLocal), models (Noticia), repository, schemas
├── dataset/             DatasetSampler: muestra estratificada por fuente → CSV
├── classifier/          capa 1: trainer, predictor (umbral 0,45), batch, calibracion
│                        capa 2 ML descartada: subclassifier, evaluacion_tipo_caso
├── llm/                 capa 2 LLM: extractor, schemas, prompt, batch, evaluacion
├── embeddings/          Embedder (ABC), LocalEmbedder, VoyageEmbedder, OpenAIEmbedder, pipeline
├── rag/                 Retriever, RAGFilters; eval/ (BM25, métricas IR, carga del eval set)
└── mcp_server/          server (FastMCP + /health), deps, schemas (Pydantic)
alembic/versions/        migraciones 0001–0010
scripts/                 evaluaciones, calibración, backup/restore, crontab, setup del modelo
data/                    prompt_ufem.md, rag_eval_set.yaml, eval_generacion.json
docs/                    resultados, ADRs, postmortems, protocolos (índice: docs/README.md)
openspec/                specs vigentes, changes activos y archivados
tests/                   ~400 tests (pytest) — ver README § Tests
```

| Módulo | Responsabilidad | Entradas → salidas |
|---|---|---|
| `scrapers/` | Descargar listados y artículos, extraer título, cuerpo y fecha | URL de sección → `RawArticle` (generador) |
| `scrapers/runner.py` | Correr los 10 scrapers en paralelo, limpiar texto y persistir | `RawArticle` → filas `noticias` + `ScrapeStats` |
| `pipeline/` | `clean_text`: HTML → texto plano, colapsa espacios. `normalize_date`: descarta fechas anteriores a `FECHA_LIMITE` | — |
| `storage/` | Único punto de acceso a la tabla `noticias` (patrón Repository) | — |
| `dataset/` | Muestreo para etiquetado manual (n=48 por fuente, seed 42, CSV UTF-8 con BOM) | corpus → CSV |
| `classifier/` | Capa 1: entrenamiento, calibración del umbral y clasificación batch | `sin_clasificar` → `relevante`/`irrelevante` + score |
| `llm/` | Capa 2: una llamada al LLM por noticia, validación con Pydantic, persistencia | `relevante` sin procesar → `tipo_caso`, UFEM, auditoría |
| `embeddings/` | Generar y guardar vectores; validar dimensión | `relevante` sin embedding → `embedding vector(768)` |
| `rag/` | Recuperación por similitud coseno con filtros | consulta → `RetrievalResult` |
| `mcp_server/` | Exponer el corpus como tools MCP + `/health` | JSON-RPC MCP → modelos Pydantic |
| `ingest.py` | Orquestar las 4 etapas con reintentos y lock | — |

---

## 4. Pipeline de ingesta

### 4.1 Etapas

`python -m femiscraper.main ingest` (`cmd_ingest` en `main.py`) arma 4 etapas y las ejecuta con
`IngestPipeline` (`ingest.py`):

| # | Etapa | Qué hace | Sobre qué filas | Detalle que reporta |
|---|---|---|---|---|
| 1 | `scrape` | Corre los 10 scrapers (`ScraperRunner`) | URLs nuevas desde `FECHA_LIMITE` | `guardadas`, `duplicadas`, `invalidas` |
| 2 | `classify` | Capa 1 con `models/classifier.joblib` | `clasificacion = 'sin_clasificar'` | conteo por clase |
| 3 | `embed` | e5-base, lotes de 32 notas, nota completa en fragmentos | `relevante` con `embedding_at IS NULL` | `embebidas`, `fallidas` |
| 4 | `extraer` | Capa 2 vía LLM | `relevante` con `tipo_caso IS NULL AND llm_model IS NULL` | `total`, `no_aplica`, `abstenciones`, `errores_llm`, `con_ufem` |

Comportamiento (verificado en `ingest.py` y `main.py`):

- **Secuencial con corte:** si una etapa falla después de sus reintentos, las siguientes no corren.
- **Reintentos:** `--retries` (default 1) con backoff exponencial `backoff_base × 2^(intento−1)`
  (`--backoff-base`, default 30 s). `KeyboardInterrupt` y `SystemExit` no se reintentan.
- **Lock anti-solapamiento:** `pg_try_advisory_lock(764301001)` en una conexión dedicada. Si otra
  ingesta lo tiene, la corrida termina con exit 0 sin hacer nada.
- **Resumen estable para logs:** `format_resumen` imprime `INGEST RESUMEN`, una línea por etapa y
  `TOTAL: ok|FALLO`. Exit code 0 si todas las etapas terminaron bien, 1 si no.
- **Degradación de la capa 2:** sin `OPENCODE_GO_API_KEY` la etapa devuelve `skipped_sin_key` y el
  ingest sigue. Si había cola y **todas** las noticias fallaron, la etapa lanza `RuntimeError` y el
  resumen dice `FALLO` (corrección del postmortem de la capa 2). Errores parciales no tumban la
  ingesta.
- **Idempotencia:** cada etapa toma solo lo que le falta (URL no existente, `sin_clasificar`,
  sin embedding, sin procesar por la capa 2). Re-ejecutar no duplica trabajo.

Ejemplo real (log del scheduler en producción, 2026-10-12 13:00 hora de Jujuy):

```
INGEST RESUMEN
  scrape: ok  intentos=1  11 guardadas, 0 duplicadas, 0 invalidas  (75.3s)
  classify: ok  intentos=1  3 relevante, 8 irrelevante  (2.4s)
  embed: ok  intentos=1  3 embebidas, 0 fallidas  (16.2s)
  extraer: ok  intentos=1  3 total, 2 no_aplica, 0 abstenciones, 0 errores_llm, 0 con_ufem  (14.1s)
  TOTAL: ok  (108.0s)
```

### 4.2 Scheduler

```mermaid
flowchart LR
    SCH["scheduler<br/>docker:cli + tzdata<br/>BusyBox crond -f -d 2<br/>TZ=America/Argentina/Jujuy"]
    CT["scripts/crontab<br/>0 6 * * * y 0 13 * * *"]
    SOCK[/"/var/run/docker.sock"/]
    IJ["docker compose run --rm ingest-job<br/>(imagen serve, efímero)"]
    PG[(postgres)]
    SCH -- lee --> CT
    SCH -- vía --> SOCK --> IJ --> PG
    IJ -. "salida >> /proc/1/fd/1" .-> SCH
```

- El servicio `scheduler` (profile `cron`) corre BusyBox `crond` en primer plano. A las 06:00 y 13:00
  (hora de Jujuy) ejecuta `cd <proyecto> && docker compose run --rm ingest-job`, usando el socket de
  Docker del host. La salida del job se redirige al stdout del PID 1, así que aparece en
  `docker logs femiscraper-scheduler-1`.
- Tres restricciones de BusyBox `crond` que ya causaron un incidente
  (`docs/postmortem-scheduler-crond.md`):
  1. **El crontab tiene que ser de root.** `crond` descarta en silencio los crontabs cuyo dueño no
     coincide con el nombre del archivo. Por eso el compose monta `scripts/crontab` en
     `/etc/crontab.src` y el `command` lo copia a `/etc/crontabs/root` con `chown root:root` y
     `chmod 600` antes de `exec crond`. Editar el crontab requiere reiniciar el servicio.
  2. **Log a stderr (`-d 2`), nunca a syslog (`-l`).** En el contenedor no hay syslog.
  3. **Path absoluto inlineado** en cada línea del crontab (BusyBox no soporta `VAR=valor`) y
     `tzdata` instalado en la imagen para que `TZ` tenga efecto.
- El proyecto se monta en el mismo path absoluto que en el host (`.:${PWD}`), para que el
  `docker compose run` interno resuelva las rutas relativas del compose igual que afuera.
- Guard de regresión: `tests/test_scheduler_config.py`.

En el servidor de producción el crontab apunta a `~/code/femiscraper`, que es un symlink al
disco de datos (donde está el clon). El scheduler se creó desde `~/code/femiscraper`, así que el
mount y el `cd` coinciden.

---

## 5. Capa de scraping

### 5.1 Contrato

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

`BaseScraper` (`scrapers/base.py`):

- Constructor inyectable: `fecha_limite`, `delay_articulo` (2,0 s), `delay_pagina` (3,0 s),
  `user_agent`, `timeout` (15 s).
- `scrape()` es un **generador**: produce artículos de a uno y nunca acumula en memoria.
- `_get(url)`: hasta 3 reintentos con esperas de 5, 15 y 45 s; tras cada GET exitoso espera
  `delay_articulo` + jitter uniforme de 0–0,5 s.
- Todos los scrapers usan `session.verify = False`: varios medios tienen certificados inválidos.

Algoritmo común: recorrer el listado de policiales (paginado o API); por cada URL, si
`fecha < fecha_limite` se corta, si la URL ya existe se saltea (`repo.existe`), si no se descarga y se
produce; una página vacía corta el recorrido.

### 5.2 Medios

| Scraper | `fuente` | Estrategia | Particularidades |
|---|---|---|---|
| `ElTribunoScraper` | `eltribuno` | HTML paginado | Fecha desde la URL `/YYYY/MM/DD/` |
| `SomosJujuyScraper` | `somosjujuy` | HTML paginado | Fecha en JSON-LD |
| `JujuyAlMomentoScraper` | `jujuyalmomento` | HTML paginado | Fecha en JSON-LD |
| `ElSubmarinoScraper` | `elsubmarino` | HTML, 2 tags | `femicidio` + `violencia-de-genero` |
| `PregonScraper` | `pregon` | AJAX | Header `X-Requested-With`; IDs pueden ser negativos. **Sin notas en la web del 2026-11-06 al 2026-12-09:** el diario dejó de publicar notas en la web y pasó a una edición impresa digital (flipbook de páginas escaneadas, solo para suscriptores). Esa edición no se scrapeó: requiere una cuenta de suscriptor y OCR, y no hay permiso del diario (decisión de Jorge, 2026-11-22). **Volvió a publicar en la web el 2026-12-10** y la fuente está activa otra vez. El sitemap confirma que no hay hueco: los ids propios son correlativos (31385 y 31386 son del 05/11 y 31387 ya es del 10/12; verificado el 2026-12-19, `openspec/changes/recuperar-hueco-ingesta`) |
| `TodoJujuyScraper` | `todojujuy` | HTML paginado | Fecha en texto ("19 de abril de 2026") |
| `QuePasaJujuyScraper` | `quepasajujuy` | Botón "Ver más" (POST a `/0/seccion/list/ajax.vnc`; `?page=N` dejó de funcionar el 2026-11-12) | Fecha en español abreviado. **User-Agent propio** (`femiscraper/1.0 (investigación académica UNJu)`): desde el 2026-11-12 el sitio responde 403 a cualquier User-Agent de navegador |
| `JujuyNoticiasScraper` | `jujuynoticias` | WP REST API | `search=policial` (la categoría `policiales` del sitio está vacía). Fuente marginal: la búsqueda trae casi solo partes institucionales |
| `PortalDelNorteScraper` | `portaldelnorte` | HTML paginado | Dominio `portaldelnortejujuy.com.ar` |
| `JujuyAlDiaScraper` | `jujuyaldia` | WP REST API | Categoría policiales id 6; 100 posts por request |

Patrones HTML de referencia: `openspec/references/crashscraper-patterns.md`. Validación inicial de
las fuentes: `docs/validacion-fuentes-2026-04-19.md`.

### 5.3 ScraperRunner

`ThreadPoolExecutor` con un worker por scraper (I/O-bound, sin asyncio), una sesión SQLAlchemy por
scraper, `clean_text` sobre el contenido, y `ScrapeStats` (`guardadas`, `duplicadas`, `invalidas`,
`error`) por medio. **Deduplicación por URL exacta**: varias notas del mismo hecho se conservan a
propósito.

Un scraper que falla no corta a los demás ni la ingesta, pero queda identificado: `ScrapeStats.error`
lleva el tipo y el mensaje de la excepción. La etapa `scrape` de la ingesta convierte cada error en un
aviso, y agrega uno por cada medio cuyo hueco sin notas nuevas supera su umbral: el doble del p90 de
sus huecos de los últimos 90 días, con mínimo `ALERTA_FUENTE_DIAS` (4). El umbral es por medio porque
los chicos tienen huecos normales largos (`portaldelnorte` hasta 22 días). El resumen los lista
(`AVISO …`) y cierra con `TOTAL: ok con avisos (N)`; el código de salida no cambia
(`femiscraper/vigilancia.py`, cambio `vigilar-fuentes`).

---

## 6. Modelo de datos

### 6.1 Tabla `noticias`

Definida en `femiscraper/storage/models.py`; el schema se crea **solo** con Alembic
(`alembic upgrade head`), nunca con `create_all()`.

| Grupo | Columna | Tipo | Nulo | Quién la escribe |
|---|---|---|---|---|
| Identidad | `id` | `BIGINT` PK autoincremental | no | — |
| | `url` | `VARCHAR(512)` UNIQUE | no | scrape |
| | `fuente` | `VARCHAR(100)` | no | scrape |
| Contenido | `titulo` | `VARCHAR(512)` | no | scrape |
| | `contenido` | `TEXT` (texto plano) | no | scrape |
| | `contenido_crudo` | `TEXT` (HTML) | sí | scrape |
| | `fecha` | `DATE` (publicación) | no | scrape |
| | `fecha_scraping` | `TIMESTAMPTZ`, default `now()` | sí | base |
| Capa 1 | `clasificacion` | `clasificacion_enum`: `relevante`, `irrelevante`, `sin_clasificar` (default) | no | classify; capa 2 la baja a `irrelevante` |
| | `score_clasificacion` | `FLOAT` (P(relevante) o 1 − P) | sí | classify |
| Capa 2 | `tipo_caso` | `tipo_caso_enum`: `femicidio`, `tentativa`, `contexto`, `no_aplica` | sí | extraer / etiquetado manual |
| | `score_tipo_caso` | `FLOAT` (confianza del LLM) | sí | extraer |
| | `requiere_revision` | `BOOLEAN` (duda del LLM) | sí | extraer |
| | `fuera_de_jujuy` | `BOOLEAN`: el hecho ocurrió fuera de la provincia; `NULL` = sin determinar | sí | extraer / jurisdiccion |
| | `tipo_caso_origen` | `VARCHAR(10)`: `llm` \| `manual` (CHECK, default `llm`) | no | extraer / `revisar-capa2`. `manual` = corrección humana, que la capa 2 no pisa sin `--force` (migración `0012`) |
| | `llm_model` | `VARCHAR(100)` | sí | extraer (NULL en las correcciones manuales) |
| | `llm_fecha_extraccion` | `TIMESTAMPTZ` | sí | extraer |
| Entidades | `victimas`, `agresores`, `lugares` | `JSONB` (listas de objetos `{nombre, edad?}`, `{nombre}`, `{nombre, tipo?}`) | sí | extraer (solo `femicidio`/`tentativa`) |
| UFEM | `contexto_femicida` | `contexto_femicida_enum` (default `sin_clasificar`) | no | — (ver nota) |
| | `vinculo`, `modalidad`, `lugar_tipo`, `departamento`, `municipio` | `VARCHAR(100)` | sí | extraer |
| | `denuncias_previas` | `BOOLEAN` | sí | extraer |
| | `estado_judicial` | `estado_judicial_enum` (default `sin_dato`) | no | extraer |
| Interseccionalidad | `victima_menor`, `victima_trans`, `victima_migrante`, `victima_pueblo_orig` | `BOOLEAN` | sí | extraer |
| | `victima_adulta_mayor`, `victima_discapacidad` | `BOOLEAN` | sí | — (ver nota) |
| Índice semántico | `embedding_model`, `embedding_at` | `VARCHAR(100)`, `TIMESTAMPTZ` | sí | embed. `embedding_at IS NOT NULL` es el estado «nota indexada»; la capa 2 lo borra en `no_aplica` |

> Nota: `contexto_femicida`, `victima_adulta_mayor` y `victima_discapacidad` existen en el schema
> (diseño UFEM de la migración `0001`) pero ningún componente actual las completa: el schema de
> salida del LLM (`llm/schemas.py`) no las incluye.

**Índices:** `noticias_pkey`, `noticias_url_key` (UNIQUE), `idx_fecha`, `idx_clasificacion`,
`idx_fuente`, `idx_departamento` e `idx_victimas_gin` (GIN sobre `victimas`). Verificados en
producción con `pg_indexes`. Los vectores viven en `noticia_fragmentos`: la columna
`noticias.embedding` (vector único de la nota truncada) y su índice HNSW se eliminaron en la
migración `0011` (cambio `eliminar-embedding-por-nota`).

**Invariantes** (aplicados en `NoticiaRepository.persistir_extraccion`):

- Solo una noticia `relevante` puede recibir `tipo_caso`.
- `no_aplica` ⟹ `clasificacion = 'irrelevante'`, sin fragmentos y `embedding_at = NULL`.
- Campos UFEM y entidades solo si `tipo_caso ∈ {femicidio, tentativa}` (desde `0008`).
- Una etiqueta existente no se sobrescribe sin `--force`.

### 6.1 bis Tabla `noticia_fragmentos` (índice semántico)

Una fila = un fragmento de una nota relevante con su vector. Es la tabla sobre la que se busca.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | `BIGSERIAL` PK | |
| `noticia_id` | `BIGINT` NOT NULL | FK a `noticias(id)`, `ON DELETE CASCADE` |
| `orden` | `SMALLINT` NOT NULL | Posición del fragmento en la nota, desde 0. `UNIQUE (noticia_id, orden)` |
| `texto` | `TEXT` NOT NULL | El fragmento, sin el título ni el prefijo del modelo |
| `embedding` | `vector(768)` NOT NULL | Vector de `"{título}. {fragmento}"` |
| `embedding_model` | `VARCHAR(100)` NOT NULL | |

Índices: `idx_noticia_fragmentos_embedding_hnsw` (HNSW, `vector_cosine_ops`, `m = 16`,
`ef_construction = 64`) e `idx_noticia_fragmentos_noticia`. Los fragmentos de una nota se
reemplazan todos juntos (`NoticiaRepository.guardar_fragmentos`). Estado en producción al
2026-11-14: 6.034 fragmentos de 2.492 notas (2,4 por nota; 750 notas con un solo fragmento, máximo
23), 58 MB con índices.

### 6.1 ter Tabla `revisiones_capa2` (auditoría de la revisión humana)

Una fila por revisión de la capa 2 (`revisar-capa2 corregir|confirmar`); solo se agregan filas.
Guarda el estado anterior de la nota (`clasificacion`, `tipo_caso`, `fuera_de_jujuy`,
`llm_model`, `score_tipo_caso`, `requiere_revision`), el nuevo, la acción (`corregir` |
`confirmar`), el **origen de la revisión** (`muestra_aleatoria` con su `semilla`,
`cola_priorizada` o `puntual`), `revisado_por` (no se publica), `nota` y `revisado_at`. El
estado anterior permite contar una corrección como error del modelo; el origen separa la tasa
de rechazos erróneos sin sesgo (muestra aleatoria) de la cola priorizada.

### 6.2 Migraciones

| Revisión | Fecha | Cambio |
|---|---|---|
| `0001_initial` | 2026-04-25 | Tabla `noticias`, enums (`clasificacion_enum` ternario original, `contexto_femicida_enum`, `estado_judicial_enum`), índices base |
| `0002_pgvector` | 2026-05-22 | `CREATE EXTENSION vector`; columnas `embedding vector(768)`, `embedding_model`, `embedding_at`; quita `chroma_id`/`embeddings_ok` |
| `0003_hnsw_index` | 2026-05-22 | Índice HNSW coseno (aplicar después de poblar embeddings) |
| `0004_clasificacion_binaria` | 2026-08-12 | `clasificacion_enum` pasa a binario (`femicidio`/`tentativa` → `relevante`); nueva columna `tipo_caso` (`femicidio`, `tentativa`, `contexto`). Downgrade con pérdida |
| `0005_score_tipo_caso` | 2026-08-25 | `score_tipo_caso` |
| `0006_llm_fields` | 2026-08-30 | `llm_model`, `llm_fecha_extraccion` |
| `0007_no_aplica_y_revision` | 2026-08-30 | Valor `no_aplica` en `tipo_caso_enum`; columna `requiere_revision`. Separa rechazo de duda |
| `0008_limpiar_ufem_sin_caso` | 2026-08-30 | Limpieza de datos: borra UFEM/entidades de notas que no son `femicidio`/`tentativa` (el LLM había inventado nombres). Irreversible por diseño |
| `0009_noticia_fragmentos` | 2026-11-14 | Tabla `noticia_fragmentos` con su índice HNSW. No toca los datos de `noticias` |
| `0010_fuera_de_jujuy` | 2026-11-15 | Columna `fuera_de_jujuy`: marca las notas sobre hechos de otras provincias, que se conservan en el corpus |
| `0011_drop_embedding_nota` | 2026-11-22 | Elimina `noticias.embedding` y su índice HNSW (el índice vive en `noticia_fragmentos`). Downgrade recrea la estructura vacía |
| `0012_revision_capa2` | 2026-11-22 | Columna `tipo_caso_origen` (backfill: `manual` donde `llm_model IS NULL` y hay `tipo_caso`) y tabla `revisiones_capa2` |

Producción está en `0012` (2026-11-22).

---

## 7. Clasificación en dos capas

### 7.1 Por qué dos capas

El diseño original era un clasificador ternario (`femicidio` / `tentativa` / `irrelevante`). Con
398 noticias etiquetadas (23 `femicidio`, 19 `tentativa`) logró **F1 macro 0,653**, debajo del
criterio de 0,80 (`docs/clasificador-resultados-f3b.md`). En reunión con la co-directora
(2026-06-15, ratificada el 2026-07-10) se reformuló a un esquema de dos capas
(`docs/protocolo-etiquetado-binario.md`):

- **Capa 1:** binaria, relevancia temática (¿la nota trata violencia de género contra mujeres?).
- **Capa 2:** granularidad (`femicidio` / `tentativa` / `contexto`) solo sobre lo relevante.

### 7.2 Capa 1 — TF-IDF + regresión logística

| Aspecto | Valor | Fuente |
|---|---|---|
| Modelo | `TfidfVectorizer(ngram_range=(1,2), max_features=50000, sublinear_tf=True)` + `LogisticRegression(class_weight='balanced', max_iter=1000, C=1.0)` | `classifier/trainer.py` |
| Texto de entrada | `titulo + " " + contenido` | `classifier/batch.py` |
| Dataset | 398 noticias, 70 `relevante` (prevalencia 0,176), columna `Clasificador Binario` de `dataset_labels_binario.csv` | `docs/calibracion-umbral.md` |
| Umbral de decisión | **0,45** sobre P(`relevante`) | `classifier/predictor.py` (`UMBRAL_RELEVANTE_DEFAULT`) |
| AUC-PR / ROC-AUC | 0,886 / 0,959 | `docs/calibracion-umbral.md` |
| **F1(`relevante`), CV anidada 5×5** | **0,806 ± 0,103** (P 0,798, R 0,814) | ídem |
| Criterio del TF | F1(`relevante`) ≥ 0,80 → cumplido | ídem |
| Artefacto | `models/classifier.joblib` (no versionado en git) | `.gitignore` |

El umbral 0,45 se eligió en un fold interno en los 5 folds externos (estable) y prioriza el recall:
la capa 2 filtra después los falsos positivos. Reproducción: `scripts/calibrar_umbral.py`.

> [!warning] Reproducibilidad
> `dataset_labels_binario.csv` (el set de entrenamiento de la capa 1) está en `.gitignore`. Existe en
> el clon del servidor pero no en el repositorio. Sin ese archivo no se puede re-entrenar ni
> recalibrar la capa 1 desde un clon limpio.

### 7.3 Capa 2 — primer intento: sub-clasificador estadístico (descartado)

TF-IDF + LR sobre 73 noticias anotadas (`dataset_tipo_caso.csv`), con criterio pre-registrado de
precisión ≥ 0,90 por clase. Resultado: precisión de `femicidio` **0,683** en fold externo con
cobertura 49 %; F1 macro 0,813 sin abstención. **Resultado negativo**: la capa 2 no es viable con ML
estadístico y este volumen de anotación (`docs/subclasificador-tipo-caso.md`). El código queda en
`classifier/subclassifier.py` y `classifier/evaluacion_tipo_caso.py`, sin uso en producción.

### 7.4 Capa 2 — LLM (producción)

| Aspecto | Valor | Fuente |
|---|---|---|
| Modelo | `openai/deepseek-v4.1-flash` en producción (`LLM_MODEL`; el default de `config.py` sigue en `openai/deepseek-v4-flash`, que el proveedor dejó de servir a fines de octubre de 2026) vía OpenCode Go (`https://opencode.ai/zen/go/v1`), mismo proveedor que el chatbot | `config.py`, `.env` |
| Cliente | LiteLLM `completion`, `temperature=0.1`, `max_tokens=4096`, `timeout=LLM_TIMEOUT` (120 s), `num_retries=LLM_NUM_RETRIES` (2) | `llm/extractor.py` |
| Headers | `x-opencode-session` aleatorio por request + `User-Agent: femiscraper/1.0` (exigidos por el proveedor desde 2026-09-07) | ídem |
| Prompt | `data/prompt_ufem.md`, versionado en git (copiado a la imagen `serve`) | `llm/prompt.py`, `Dockerfile` |
| Salida | JSON validado con `ResultadoExtraccion` (Pydantic): `tipo_caso`, `confianza`, `requiere_revision`, `fuera_de_jujuy`, víctima, edad, agresor, vínculo, modalidad, lugar, departamento, municipio, denuncias previas, estado judicial, 4 flags interseccionales | `llm/schemas.py` |
| Umbral de confianza | `LLM_UMBRAL_CONFIANZA` = 0,6: por debajo, `tipo_caso = NULL` y `requiere_revision = true` | `config.py`; `.env` de producción |
| Set de evaluación | 73 noticias doradas (26 `femicidio`, 21 `tentativa`, 26 `contexto`, tras corregir 2 etiquetas) | `docs/capa2-llm.md` |
| **Resultado vigente (prompt v5)** | **F1 macro 0,928**; precisión `femicidio` 0,962; recall `tentativa` 0,810; cobertura 100 %; 0 rechazos erróneos | `docs/capa2-llm.md` |
| Resultado del punto de decisión (v2) | F1 macro 0,908 sobre 65 de las 73 (las 8 restantes eran un bug del prompt) | ídem |

**Tres salidas** (desde la migración `0007`):

| Salida | `tipo_caso` | `requiere_revision` | Efecto |
|---|---|---|---|
| Clasificación | `femicidio` / `tentativa` / `contexto` | `false` (o `true` si el modelo la marca dudosa) | Queda `relevante` e indexada |
| Rechazo | `no_aplica` | `false` | Falso positivo de la capa 1: pasa a `irrelevante` y se borra el embedding |
| Duda | `NULL` | `true` | Confianza < umbral: queda `relevante` e indexada, a revisión manual |

Comportamiento en producción:

- La corrida completa del 2026-08-30 procesó 619 noticias en 2 h 49 min sin errores y rechazó como
  `no_aplica` el **39,4 %** de lo que la capa 1 había marcado relevante (`docs/capa2-llm.md`).
- Al 2026-10-12 hay 388 rechazos `no_aplica` y 52 notas con `requiere_revision` (7,3 % de las 716
  relevantes; ver `openspec/changes/revisar-capa2`).
- Las correcciones manuales (las 73 doradas y lo corregido con `revisar-capa2`) tienen
  `tipo_caso_origen = 'manual'` y `llm_model IS NULL`, y no se sobrescriben sin `--force`.
- `extraer --reset-llm` devuelve a la cola lo que extrajo el LLM (`tipo_caso_origen = 'llm'` con
  `llm_model` no nulo), restituye las `no_aplica` a `relevante` y no toca las manuales. Los
  embeddings los regenera la siguiente etapa `embed`.
- Las correcciones humanas se hacen con `revisar-capa2` (desde la migración `0012`; antes era SQL
  directo, como las notas 1647 y 1057 el 2026-10-12 y la 1076 el 2026-11-22). Cada una queda en
  `revisiones_capa2` con el estado anterior y el origen de la revisión. Ver `docs/capa2-llm.md`.
- Los campos UFEM todavía no tienen evaluación de precisión/recall (pendiente en
  `docs/capa2-llm.md`). Lo verificado: los nombres de víctima de notas `femicidio` aparecen
  textualmente en la nota de origen (ídem, corrida del 2026-08-30).

---

## 8. Embeddings y retrieval

### 8.1 Embeddings

- `Embedder` (ABC): `name`, `dim`, `embed_documents`, `embed_query` y `tokenizador` (el del modelo
  en `LocalEmbedder`; una aproximación por palabras en los embedders por API).
- Modelos registrados en `main.py` (`_EMBEDDER_FACTORIES`): `intfloat/multilingual-e5-base` (768,
  prefijos `passage: ` / `query: `), `paraphrase-multilingual-mpnet-base-v2` (768),
  `hiiamsid/sentence_similarity_spanish_es` (768), `voyage-3` (1024) y `text-embedding-3-small`
  (1536). También acepta un directorio local con un modelo (`Path.is_dir()`).
- **Producción:** `intfloat/multilingual-e5-base`, en CPU (`device="cpu"`). Todas las filas
  embebidas tienen el mismo `embedding_model`.
- **Texto embebido (desde el 2026-11-14): la nota completa, en fragmentos con el título.** Antes
  se embebía solo `contenido` y e5 truncaba en silencio a 512 tokens: el 66 % de las notas
  indexadas perdía texto (mediana, 38 % de la nota) y el título no entraba al vector. Ahora
  (`femiscraper/embeddings/fragmentos.py`):
  1. `texto_para_indexar` quita el relleno conocido: el pie del canal de WhatsApp de Todo Jujuy,
     las etiquetas «Temas relacionados» de Somos Jujuy y las oraciones repetidas de 25 caracteres
     o más. Reduce el texto a indexar del corpus a casi la mitad. **No modifica
     `noticias.contenido`.**
  2. `fragmentar` parte el texto en ventanas de 440 tokens que avanzan de a 220, medidas con el
     tokenizador del modelo. Una nota que cabe en una ventana queda en un solo fragmento.
  3. A cada fragmento se le antepone el título (hasta 48 tokens) y se guarda un vector por
     fragmento en `noticia_fragmentos`. Ningún fragmento supera los 512 tokens del modelo.
- `EmbeddingPipeline` valida que `embedder.dim == EMBEDDING_DIM` (la columna es `vector(768)`): los
  modelos de 1024 y 1536 dimensiones fallan con un error que pide una migración. Lotes de 32
  notas; los fragmentos de cada nota se persisten juntos en un savepoint; si falla un lote se corta
  la corrida.
- **Hilos de CPU:** el modelo local corre con `EMBEDDING_THREADS` hilos (2 por defecto). El
  servidor se reinició solo el 2026-11-14 bajo una carga sostenida de 6 núcleos; el reindexado
  completo se hace desde otra máquina (§ 13.3).

### 8.2 Retrieval

- `Retriever.retrieve(query, filtros)`: `embed_query` → `NoticiaRepository.buscar_por_similitud` →
  `RetrievalResult` (`docs` con `rank` y `distancia`, `duracion_ms`, `embedder_model`).
- Distancia coseno (`<=>` de pgvector) sobre `noticia_fragmentos`. Cada nota aparece una sola vez, con la distancia de su fragmento más
  cercano. Como varios de los fragmentos más cercanos pueden ser de la misma nota, se piden
  `top_k × 4` (mínimo 40) y se agrupa; si no alcanza se duplica el límite. La consulta usa la
  búsqueda iterativa de pgvector (`hnsw.iterative_scan = relaxed_order`) para que los filtros
  selectivos devuelvan `top_k` completo. `top_k` va de 1 a 100 en el `Retriever`.
- La firma de `buscar_por_similitud` y la respuesta del MCP no cambiaron: siguen devolviendo
  notas completas, no fragmentos.
- `RAGFilters`: `clasificacion` (validada contra `relevante`, `irrelevante`, `sin_clasificar`),
  `fuente`, `fecha_desde`, `fecha_hasta`. Como solo las relevantes se indexan, el índice es, en la
  práctica, el conjunto de relevantes.

### 8.3 Resultados de la evaluación (F4/F5, 2026-10-12)

Corpus congelado de 206 relevantes, 23 consultas validadas por la co-directora y completadas por
pooling (`docs/eval_retrieval.md`):

| Sistema | MRR | P@5 | R@5 | nDCG@5 |
|---|---:|---:|---:|---:|
| **multilingual-e5-base** (producción) | **0,558** | 0,296 | **0,422** | **0,474** |
| BM25 | 0,551 | 0,278 | 0,366 | 0,417 |
| Híbrido e5 + BM25 (RRF, k = 60) | 0,603 | 0,304 | 0,410 | 0,465 |
| paraphrase-multilingual-mpnet | 0,411 | 0,209 | 0,201 | 0,275 |
| spanish-similarity (BETO) | 0,362 | 0,148 | 0,251 | 0,268 |

- e5 supera con significancia a BETO (MRR y nDCG@5) y a mpnet (nDCG@5): se mantiene en producción
  (`docs/eval_embedders.md`).
- e5 y BM25 **empatan** (MRR +0,007, p = 0,95, bootstrap pareado).
- El híbrido no mejora con significancia (MRR +0,045, p = 0,54): diferido en el ADR 0003.
- Los modelos comerciales (`voyage-3`, `text-embedding-3-small`) se excluyeron de la evaluación
  (`docs/eval_embedders.md` § "Excluidos del plan original").

### 8.4 Indexado de la nota completa (2026-11-14)

Mismo modelo, mismas 23 consultas, corpus congelado de 202 relevantes (4 de las 206 originales se
corrigieron después). Detalle en `docs/eval_retrieval.md` § 10.

| Sistema | MRR | P@5 | R@5 | nDCG@5 |
|---|---:|---:|---:|---:|
| e5, nota truncada (índice anterior) | 0,558 | 0,296 | 0,422 | 0,474 |
| e5, nota truncada + título | 0,629 | 0,313 | 0,444 | 0,519 |
| **e5, nota completa en fragmentos + título + limpieza (índice desplegado)** | **0,669** | **0,339** | **0,469** | **0,549** |

- Contra el índice anterior: MRR +0,112 (p = 0,049) y nDCG@5 +0,075 (p = 0,003), bootstrap pareado.
- El índice desplegado, consultado por el mismo camino que el MCP, da exactamente los números de
  la evaluación fuera de línea.
- La configuración de fragmentos se eligió entre 14 variantes sobre las mismas 23 consultas, así
  que esas cifras son optimistas; lo que se sostiene en las 14 es que todas superan al índice
  anterior.

---

## 9. Servidor MCP

### 9.1 Servidor

- `femiscraper/mcp_server/server.py`: `FastMCP("femiscraper")` montado como app ASGI con transporte
  **HTTP Streamable** en `MCP_PATH` (`/mcp`). `mcp-serve` lo levanta con uvicorn.
- **Lifespan:** al arrancar construye el `Retriever` (carga e5 una sola vez) y la fábrica de
  sesiones; mientras tanto `/health` responde `503 {"status":"starting"}`, después
  `200 {"status":"ok"}`.
- Bind por defecto `0.0.0.0:8001` (`MCP_HOST`, `MCP_PORT`). Puerto 8001 porque en el host conviven
  servicios del chatbot en 8000.
- **Acceso público sin registro, con límite y registro de consultas** (change `mcp-publico`).
  Se publica en `https://mcp.siempre-vivas.com/mcp` por Caddy (red `caddy_edge`), que agrega
  `X-Siempre-Vivas-Origen: publico`. En el host el puerto sigue en `127.0.0.1`, y el chatbot llega
  sin ese header por la red Docker `siempre_vivas_net` (origen `interno`, sin límite).
- **`mcp_server/acceso.py`:** el decorador `consulta_registrada` envuelve las 5 tools y recibe el
  `Context` de FastMCP, que queda fuera del schema. Para lo público aplica tres cosas:
  - un límite por cliente: `MCP_LIMITE_POR_MINUTO` = 60 y `MCP_LIMITE_POR_HORA` = 600 llamadas a
    tools, en ventanas deslizantes en memoria (`tools/list` no cuenta);
  - como máximo `MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS` = 2 `buscar_noticias` a la vez (e5 en CPU);
    la siguiente espera 30 s y después falla con "servicio ocupado";
  - una fila en `mcp_consultas` por cada llamada, interna o pública: tool, argumentos recortados
    a 300 caracteres, resultados, duración, error, cliente (`clientInfo`) y sesión.
- **Identidad sin IP:** el cliente se identifica con HMAC-SHA256 de la IP (`X-Forwarded-For`) usando
  `MCP_SAL_IP` y la fecha, recortado a 16 caracteres. Es estable en el día y no reversible sin el
  secreto. Sin `MCP_SAL_IP`, las llamadas públicas se rechazan. Si falla el registro, la tool
  responde igual.
- **Retención:** `mcp-purgar-consultas` corre todos los días desde el crontab y borra lo que tenga
  más de `MCP_RETENCION_DIAS` = 180 días. El resumen se ve con `mcp-consultas --dias N`.
- **Hosts permitidos** (protección DNS rebinding del SDK): `MCP_HOSTS_PERMITIDOS`
  (`mcp.siempre-vivas.com`, `femiscraper-mcp:8001`, `localhost:8001`, `127.0.0.1:8001`); otro
  `Host` recibe 421.
- **Instrucciones de uso cuidado** en `initialize`: citar medio y fecha, nombrar a las víctimas como
  personas, advertir el subregistro y no presentar como jujeños los hechos `fuera_de_jujuy`.
- Errores: `ValueError` → `ToolError` con el mensaje; cualquier otra excepción → `ToolError("error
  interno del servidor")` y log.
- Path canónico sin barra final: `/mcp` (con `/mcp/` responde 307 según
  `docs/mcp-chatbot-sv-conexion.md`).

### 9.2 Tools

Firmas tomadas de `server.py`; modelos de respuesta de `mcp_server/schemas.py`.

Todas las tools que devuelven noticias usan `NoticiaSnippet`: `id`, `titulo`, `fuente`, `fecha`,
`url`, `clasificacion`, `tipo_caso`, `requiere_revision` (NULL → `false`) y `snippet` (primeros 500
caracteres del contenido; 200 en `listar_por_filtros`). Cada tool tiene descripción (docstring):
cuándo usarla, cómo enumerar un período y que devuelve notas, no casos.

| Tool | Parámetros (tipo, default) | Backend | Respuesta |
|---|---|---|---|
| `buscar_noticias` | `query: str` (obligatorio, no vacío); `top_k: int = 5` (1–100); `clasificacion: list[str] \| None`; `fuente: list[str] \| None`; `fecha_desde: date \| None`; `fecha_hasta: date \| None`; `tipo_caso: list[str] \| None` | `Retriever` (similitud coseno, `top_k` por llamada) | `BusquedaResult`: `query`, `embedder_model`, `duracion_ms`, `n_resultados`, `docs` (snippets + `rank`, `distancia`) |
| `consultar_caso` | `id: int` (id de **noticia**) | `obtener_por_id` | `NoticiaCompleta`: snippet + `contenido`, `departamento`, `score_clasificacion`, `victimas`, `agresores`, `lugares` |
| `estadisticas` | `fecha_desde: date \| None`; `fecha_hasta: date \| None` | `agregados` | `EstadisticasOut`: `total`, `por_clasificacion`, `por_fuente`, `por_departamento` (cuenta notas de toda la tabla) |
| `listar_por_filtros` | `fuente: str \| None`; `departamento: str \| None`; `fecha_desde`, `fecha_hasta: date \| None`; `clasificacion: list[str] \| None`; `tipo_caso: list[str] \| None`; `limit: int = 50` (1–200); `offset: int = 0` | `contar_por_filtros` + `listar_por_filtros` (orden `fecha DESC, id DESC`) | `ListaPaginadaResult`: `total` (conteo real), `offset`, `n_resultados`, `hay_mas`, `docs` |
| `buscar_texto` | `termino: str` (obligatorio, no vacío); `limit: int = 20` | `buscar_texto` (`ILIKE` en título o contenido, sin orden explícito) | `ListaResult` |

El filtro `tipo_caso` acepta `femicidio`, `tentativa` y `contexto` (no `no_aplica`) y suma las
abstenciones de la capa 2 (`tipo_caso` NULL, `requiere_revision` true, relevantes). Desplegado el
2026-10-25 (`exponer-tipo-caso-mcp`). El MCP **no** expone `score_tipo_caso` ni los campos UFEM
(`vinculo`, `modalidad`, `estado_judicial`, etc.), ni agregados por `tipo_caso` en `estadisticas`
(contarían notas, no casos; bloqueado por `add-caso-entity`).

Otras observaciones del código:

- `buscar_texto` y `listar_por_filtros` sin filtro de clasificación incluyen notas `irrelevante`.

### 9.3 Consumidores

| Cliente | Configuración |
|---|---|
| Público (periodistas, investigadoras) | `https://mcp.siempre-vivas.com/mcp`; instrucciones por cliente en la landing (`/para-investigar`) |
| Chatbot Siempre Vivas (`chatbot-api-1`, producción) | `FEMISCRAPER_MCP_URL=http://femiscraper-mcp:8001/mcp` por la red `siempre_vivas_net` (verificado con `docker inspect`). Detalle: `docs/mcp-chatbot-sv-conexion.md` |
| Claude Code | `.mcp.json` → `http://localhost:8001/mcp` |
| OpenCode | `opencode.json` → `http://localhost:8001/mcp`. Transcript: `docs/demo-transcript-opencode.md` |
| Otros | `docs/mcp-client-config.md` |

---

## 10. CLI

`python -m femiscraper.main <subcomando>` (también `femiscraper <subcomando>` si el paquete está
instalado). Flags verificados en `main.py`:

| Subcomando | Flags | Qué hace |
|---|---|---|
| `scrape` | `--fuente ID` \| `--all` (uno obligatorio) | Scraping de un medio o de los 10 |
| `stats` | — | Total, fecha más antigua y más reciente por fuente |
| `sample` | `--n 48`, `--output dataset_labels.csv`, `--seed 42`, `--fuente` | Muestra estratificada para etiquetar |
| `train` | `--csv dataset_labels.csv`, `--label-col etiqueta`, `--output models/classifier.joblib`, `--cv 5` | Entrena la capa 1 e imprime métricas de CV. **Nota:** `--cv` se parsea pero el trainer usa 5 folds fijos |
| `classify` | `--model models/classifier.joblib`, `--batch-size 256`, `--dry-run` | Capa 1 sobre `sin_clasificar` |
| `embed` | `--model`, `--batch-size 32`, `--include-unclassified`, `--dry-run`, `--reindexar`, `--threads`, `--ruta-modelo` | Indexa las relevantes pendientes (nota completa en fragmentos). `--reindexar` regenera los fragmentos de todas; `--ruta-modelo` carga los pesos desde un directorio sin cambiar el nombre registrado |
| `search` | `query`; `--top-k 5`; `--fuente` (repetible); `--clasificacion` (repetible); `--fecha-desde`, `--fecha-hasta` (`YYYY-MM-DD`); `--model`; `--output json\|text` (default `json`) | Retrieval desde la terminal |
| `extraer` | `--model`, `--umbral`, `--limit`, `--dry-run`, `--force`, `--todas`, `--reset-llm` | Capa 2 sobre relevantes |
| `jurisdiccion` | `--model`, `--limit`, `--hilos 4`, `--dry-run` | Completa `fuera_de_jujuy` en las notas ya tipificadas |
| `revisar-capa2` | `cola dudas\|rechazos [--limit]`; `muestra rechazos --semilla --n`; `corregir --id --tipo [--fuera-de-jujuy] --origen [--semilla] --por [--nota]`; `confirmar --id --origen [--semilla] --por [--nota]`; `indicadores`; `exportar --salida` | Revisión humana de la capa 2 (`docs/capa2-llm.md`) |
| `ingest` | `--retries 1`, `--backoff-base 30`, `--model`, `--batch-size 256`, `--classifier-model models/classifier.joblib` | Las 4 etapas en secuencia |
| `mcp-serve` | `--host` (`MCP_HOST`), `--port` (`MCP_PORT`), `--model` (`EMBEDDING_MODEL`) | Servidor MCP |

(El texto de ayuda de `ingest` todavía dice "scrape -> classify -> embed"; la etapa `extraer`
también corre.)

---

## 11. Configuración

`femiscraper/config.py` (`Settings`, pydantic-settings, lee `.env`, `extra="ignore"` porque el
`.env` también lleva variables de Docker como `POSTGRES_PASSWORD`).

| Variable | Tipo | Default en código | Descripción |
|---|---|---|---|
| `DB_URL` | str | — (obligatoria) | URL SQLAlchemy de Postgres |
| `FECHA_LIMITE` | date | `2025-01-01` | Fecha mínima de publicación a scrapear |
| `LOG_LEVEL` | str | `INFO` | Nivel de logging (`DEBUG` activa el echo SQL) |
| `DELAY_ARTICULO` | float | `2.0` | Espera entre artículos (s) |
| `DELAY_PAGINA` | float | `3.0` | Espera entre páginas (s) |
| `EMBEDDING_MODEL` | str | `intfloat/multilingual-e5-base` | Modelo de embeddings |
| `EMBEDDING_DIM` | int | `768` | Dimensión; debe coincidir con la columna `vector(768)` |
| `EMBEDDING_THREADS` | int | `2` | Tope de hilos de CPU del modelo local |
| `EMBEDDING_MODEL_PATH` | str | vacío | Directorio con los pesos del modelo (`scripts/setup_e5_model.sh`); el nombre registrado sigue siendo `EMBEDDING_MODEL` |
| `MCP_HOST` | str | `0.0.0.0` | Bind del MCP |
| `MCP_PORT` | int | `8001` | Puerto del MCP |
| `MCP_PATH` | str | `/mcp` | Path HTTP Streamable |
| `VOYAGE_API_KEY` | secreto | vacío | Solo para `voyage-3` (opcional) |
| `OPENAI_API_KEY` | secreto | vacío | Solo para `text-embedding-3-small` (opcional) |
| `LLM_MODEL` | str | `openai/deepseek-v4-flash` | Modelo de la capa 2 |
| `LLM_BASE_URL` | str | `https://opencode.ai/zen/go/v1` | Endpoint OpenCode Go |
| `OPENCODE_GO_API_KEY` | secreto | vacío | Credencial de la capa 2; sin ella `extraer` falla y el `ingest` la saltea |
| `LLM_UMBRAL_CONFIANZA` | float | `0.6` | Piso de confianza; por debajo, duda |
| `LLM_TIMEOUT` | float | `120.0` | Timeout por llamada (s) |
| `LLM_NUM_RETRIES` | int | `2` | Reintentos de LiteLLM ante fallos del proveedor |

Variable que no es de la app: `POSTGRES_PASSWORD`, que `docker-compose.yml` pasa al contenedor
`postgres` y usa para armar el `DB_URL` de los contenedores (`@postgres:5432`).

> [!warning] `.env.example` y el umbral
> `.env.example` trae `LLM_UMBRAL_CONFIANZA=0.0`, valor con el que la abstención es inalcanzable
> (`confianza < 0.0` nunca se cumple; ver comentario en `config.py`). Un `.env` copiado del ejemplo
> anula el default 0,6. El `.env` de producción tiene 0,6 (verificado 2026-10-12).

---

## 12. Despliegue

### 12.1 Imágenes

Monolito modular con un `Dockerfile` multi-stage (ADR 0001):

| Target | Base | Dependencias | Lo usan | Tamaño |
|---|---|---|---|---|
| `batch` | `python:3.13-slim` + uv + curl | core (`uv sync --frozen --no-dev`) | servicio `app` (profile `app`): `scrape`, `classify`, `sample`, `stats` | 723 MB (medido en dev, 2026-07-10, ADR 0001) |
| `serve` | ídem | core + extras `ml` y `llm`; copia `models/` y `data/prompt_ufem.md` | `femiscraper-mcp`, `ingest-job` | 8,4 GB en dev (ADR 0001); en Mordor 5,45 GB (`ingest-job`) y 5,34 GB (`femiscraper-mcp`) |
| `scheduler` | `docker:cli` + `tzdata` | — | `scheduler` (profile `cron`) | 184 MB en Mordor |

La imagen `serve` es pesada porque `sentence-transformers` trae PyTorch con soporte CUDA aunque el
código fuerza CPU (oportunidad documentada en el ADR 0001).

### 12.2 Servicios de `docker-compose.yml`

| Servicio | Imagen | Arranque | Puertos | Volúmenes | Redes |
|---|---|---|---|---|---|
| `postgres` | `pgvector/pgvector:pg16` | `restart: unless-stopped`; healthcheck `pg_isready` | `127.0.0.1:5432` | `postgres_data` | `default` |
| `femiscraper-mcp` | target `serve` | `restart: unless-stopped`; espera a `postgres` healthy; healthcheck `curl /health` (`start_period` 30 s) | `127.0.0.1:8001` | `hf_cache` (caché de Hugging Face) | `default`, `siempre_vivas_net` (externa) |
| `ingest-job` | target `serve` | profile `jobs`; efímero (`docker compose run --rm`) | — | `hf_cache` | `default` |
| `scheduler` | target `scheduler` | profile `cron`; `restart: unless-stopped` | — | socket de Docker, proyecto en `${PWD}`, `scripts/crontab` (ro) | `default` |
| `app` | target `batch` | profile `app` | — | código montado (hot reload) | `default` |

En los contenedores, `DB_URL` se fija a `postgresql+psycopg://femiscraper:${POSTGRES_PASSWORD}@postgres:5432/femiscraper`:
el `DB_URL` del `.env` apunta a `localhost`, que dentro de un contenedor es el propio contenedor
(guard: `tests/test_compose_db_url.py`).

### 12.3 Estado en producción (Mordor, el servidor del proyecto)

| Contenedor | Estado | Imagen construida | Notas |
|---|---|---|---|
| `femiscraper-postgres-1` | Up, healthy | — | `127.0.0.1:5432` |
| `femiscraper-femiscraper-mcp-1` | Up, healthy | 2026-11-22 | Recreado el 2026-11-22 con `eliminar-embedding-por-nota` (migración `0011`; sin `FRAGMENTOS_ACTIVOS`) (antes: 2026-11-14, 2026-10-25, 2026-10-12 y 2026-08-16). Redes `femiscraper_default` y `siempre_vivas_net` (compartida con `chatbot-api-1`) |
| `femiscraper-scheduler-1` | Up | 2026-08-06 | Último arranque 2026-09-21. Ingestas de 06:00 y 13:00 con `TOTAL: ok` el 2026-10-12 |
| `ingest-job` (efímero) | — | 2026-11-22 | Imagen al día con el código de `femiscraper/`, `alembic/` y el prompt |

> [!success] Resuelto el 2026-11-22: el MCP dejaba transacciones abiertas (`idle in transaction`)
> Después de atender una consulta, el MCP deja su conexión `idle in transaction` con un lock de
> lectura sobre `noticias`. No afecta las búsquedas, pero **bloquea cualquier migración que pida un
> lock exclusivo** (y, mientras la migración espera, encola las consultas nuevas). En el despliegue
> de la `0011` la migración quedó esperando; se resolvió reiniciando el MCP (la migración hizo
> rollback completo) y relanzándola enseguida.
>
> Causa: `buscar_noticias` reutilizaba una sesión única creada al arrancar (y la compartía entre
> hilos). Corregido en `da06635`: una sesión por request (`Retriever.con_repo`), con tests de
> regresión contra Postgres (`tests/mcp_server/test_sesiones.py`). Desplegado el mismo día:
> tras una consulta del chatbot las conexiones quedan `idle`. Se mantiene como buena práctica
> aplicar migraciones con `PGOPTIONS="-c lock_timeout=5s"`.

> [!success] Resuelto el 2026-10-12: imagen del MCP desactualizada respecto del schema
> La imagen anterior de `femiscraper-femiscraper-mcp` (2026-08-16) era previa a las migraciones
> 0005–0008 y su `models.py` declaraba `tipo_caso_enum` sin `no_aplica`: **`consultar_caso` sobre
> una noticia `no_aplica` (p. ej. id 1647) y `listar_por_filtros` sin filtro de clasificación
> fallaban** con `'no_aplica' is not among the defined enum values`.
>
> Se reconstruyó y recreó solo el MCP (`docker compose build femiscraper-mcp && docker compose up
> -d --no-deps femiscraper-mcp`; **`--no-deps` siempre**, para no recrear Postgres). Imagen nueva:
> 2026-10-12. Verificado después: `grep -c no_aplica /app/femiscraper/storage/models.py` da 1, y
> `consultar_caso(1647)`, `listar_por_filtros(limit=50)`, `buscar_noticias` y `estadisticas`
> responden sin error.
>
> **El chatbot no se reconecta solo:** tras recrear el MCP, la prueba de humo falló (respuesta sin
> fuentes; en `chatbot-api-1`, `MCPError: Session not found`). Hizo falta `docker restart
> chatbot-api-1`; después registró las tools y la prueba de humo pasó.

Disco del servidor: 80 % usado antes del rebuild y 85 % después (`df -h /`, 2026-10-12). La imagen
vieja del MCP quedó sin etiqueta (*dangling*, 5,34 GB) y la caché de build casi no liberó espacio.
Mordor aloja otros servicios; el postmortem de la capa 2 recomienda mantenerlo bajo 85 % antes de
cualquier rebuild.

---

## 13. Operación

### 13.1 Chequeo de salud

```bash
# 1. Contenedores arriba y sanos
docker ps --format '{{.Names}}\t{{.Status}}' | grep femiscraper

# 2. MCP listo
curl -sf http://127.0.0.1:8001/health        # {"status":"ok"}

# 3. Las dos últimas ingestas (06:00 y 13:00) terminaron bien
docker logs --tail 20000 femiscraper-scheduler-1 2>&1 \
  | grep -E 'INGEST RESUMEN|^\S*\s+(scrape|classify|embed|extraer|TOTAL):' | tail -12
#    "extraer: ok 0 total ... N errores_llm" con N > 0 indica la capa 2 caída

# 4. El corpus se mueve (debe dar hoy o ayer)
docker exec femiscraper-postgres-1 psql -U femiscraper -d femiscraper -Atc \
  "select max(fecha_scraping)::date from noticias"

# 5. La cola de la capa 2 no crece (debe ser 0 o pocas)
docker exec femiscraper-postgres-1 psql -U femiscraper -d femiscraper -Atc \
  "select count(*) from noticias where clasificacion='relevante' and tipo_caso is null and llm_model is null"

# 6. Disco
df -h /
```

> [!note] `docker logs --since` en Mordor
> El 2026-10-12, `docker logs --since <duración>` devolvió **cero líneas** para los contenedores de
> femiscraper aunque había logs recientes (Docker 29.7.2, driver `json-file`); `--tail N` sí los
> devuelve. Los comandos de los postmortems que usan `--since` pueden dar un falso "sin
> novedad". Causa no investigada.

### 13.2 Incidentes y postmortems

| Período | Incidente | Causa raíz | Documento |
|---|---|---|---|
| 2026-08-08 → 2026-09-06 | La ingesta programada no corrió en 29 días | BusyBox `crond` descarta en silencio un crontab que no es de root; con `-l` (syslog) el fallo era invisible. En la misma auditoría: imágenes anteriores a la capa 2, contenedores apuntando a `localhost`, imagen sin el prompt | `docs/postmortem-scheduler-crond.md` |
| 2026-09-07 → 2026-09-08 | Capa 2 caída ~36 h con `TOTAL: ok` | OpenCode Go empezó a exigir `x-opencode-session`; la falta de `tenacity` en la imagen ocultaba el error real; el stage no fallaba ante 100 % de errores | `docs/postmortem-capa2-opencode-go.md` |
| 2026-09-08 | Postgres en bucle de reinicio | Disco al 100 % por rebuilds de la imagen `serve`; se liberaron 20 GB sin pérdida de datos | ídem, § 4 |
| 2026-10-12 | Dos tools del MCP fallan sobre notas `no_aplica` | Imagen del MCP anterior a la migración `0007`. Resuelto el mismo día con rebuild del MCP y reinicio de `chatbot-api-1`, que no se reconecta solo (§ 12.3) | sin postmortem (resuelto) |
| 2026-11-12 → 2026-11-22 | `quepasajujuy` (~10 notas/día) no guardó nada durante 10 días y la ingesta reportó `ok` | El sitio empezó a responder 403 a los User-Agent de navegador; `ScraperRunner` tragaba la excepción y la etapa `scrape` sumaba ceros. Además el sitio dejó de respetar `?page=N`. Resuelto el mismo día con User-Agent propio, paginación por el botón "Ver más", reintentos en el POST, commit parcial si falla un scraper y avisos por medio en el resumen; el hueco se recuperó con un backfill (85 notas). En la misma revisión: `pregon` no publica desde el 05/11 y `jujuynoticias` no tiene notas policiales nuevas desde el 01/10 | `openspec/changes/vigilar-fuentes` |

Patrón común de los postmortems: **el camino automatizado tenía una condición que el manual no
ejercitaba, y la falla se reportaba como éxito o como silencio.** Cada caso dejó un test de
regresión (`tests/test_scheduler_config.py`, `tests/test_compose_db_url.py`,
`tests/test_dockerfile_assets.py`, `tests/llm/test_opencode_go_contract.py`).

### 13.3 Reglas operativas

- Después de tocar el CLI, las migraciones, las dependencias o el prompt: **rebuild de las imágenes
  `serve`** (`docker compose build ingest-job femiscraper-mcp`). Correr el comando en el host no
  actualiza el camino automatizado.
- Recrear el MCP siempre con `docker compose up -d --no-deps femiscraper-mcp` (nunca recrear
  Postgres) y **después reiniciar `chatbot-api-1`**: el chatbot no se reconecta solo a un MCP
  recreado (`Session not found`, verificado el 2026-10-12). Cerrar con la prueba de humo del
  chatbot.
- **No correr `pytest` en el servidor:** `tests/conftest.py` usa el `DB_URL` del `.env`, que en
  Mordor es producción (`tests/test_no_deja_basura.py` documenta un caso).
- Backups: `scripts/backup_db.sh [dir]` (`pg_dump` formato custom) y `scripts/restore_db.sh
  <archivo>` (`pg_restore --clean`).
- **No correr en Mordor cargas sostenidas de CPU** (reindexar el corpus, evaluar modelos): el
  2026-11-14 una evaluación con 6 núcleos reinició el servidor a los 5 minutos y tiró todos los
  servicios. El reindexado completo se hace desde otra máquina, contra la base por túnel SSH:

  ```bash
  ssh -f -N -L 5433:127.0.0.1:5432 <servidor>
  # DB_URL apuntando a localhost:5433 con la clave del .env del servidor
  uv run alembic upgrade head                       # si hay migraciones pendientes
  uv run python -m femiscraper.main embed --reindexar --threads 8 \
      --ruta-modelo /tmp/multilingual-e5-base       # ~9 min para 2.492 notas en una M4
  ```

  La ingesta diaria sí indexa en el servidor (pocas notas por corrida) con `EMBEDDING_THREADS=2`.
- **Volver al índice anterior:** ya no hay flag. Desde la migración `0011` el vector único por
  nota no existe; volver atrás requiere el código anterior a `eliminar-embedding-por-nota`,
  `alembic downgrade` a `0010` (recrea la columna vacía) y restaurar el backup de `noticias` o
  correr `embed --reindexar` con ese código.

---

## 14. Evaluación

| Qué se evalúa | Método | Resultado | Documento | Reproducir |
|---|---|---|---|---|
| Capa 1 (ternaria original) | CV estratificada 5 folds, 398 notas | F1 macro 0,653 (no cumple 0,80) | `docs/clasificador-resultados-f3b.md` | — |
| Capa 1 (binaria) | CV anidada 5×5, barrido de umbral 0,20–0,70 | F1(`relevante`) 0,806 ± 0,103; AUC-PR 0,886 | `docs/calibracion-umbral.md` | `scripts/calibrar_umbral.py` |
| Capa 2 ML | CV anidada, piso de precisión 0,90 | Negativo: precisión `femicidio` 0,683 | `docs/subclasificador-tipo-caso.md` | módulos `classifier/` |
| Capa 2 LLM | 73 doradas | F1 macro 0,928 (v5) | `docs/capa2-llm.md` | `scripts/evaluar_capa2.py` |
| Embeddings (F4) | 3 modelos abiertos, 23 consultas, bootstrap pareado | e5 MRR 0,558, mejor de los tres | `docs/eval_embedders.md` | `scripts/evaluar_retrieval.py` |
| Retrieval (F5) | Cranfield + pooling, vs BM25 e híbrido RRF | e5 ≈ BM25; híbrido 0,603 sin significancia | `docs/eval_retrieval.md` (+ JSON crudo) | `scripts/evaluar_retrieval.py` |
| Generación (chatbot) | 13 preguntas fijas contra el chatbot en producción | Sin documento de resultados en el repo; hallazgos citados en `openspec/changes/exponer-tipo-caso-mcp/proposal.md` | — | `scripts/evaluar_generacion_chatbot.py` |

El notebook `notebooks/evaluacion_retrieval.ipynb` quedó reemplazado por
`scripts/evaluar_retrieval.py` (aviso en su primera celda: comparaba las consultas de cada modelo
contra los vectores de e5 guardados en la base).

---

## 15. Decisiones

### 15.1 ADRs

| ADR | Estado | Decisión |
|---|---|---|
| [0001](docs/adr/0001-monolito-modular.md) | Aceptada (2026-07-10) | Monolito modular con imágenes `batch` y `serve`; scheduler `crond` dentro del compose (frente a Ofelia y cron del host); criterios medibles para extraer microservicios |
| [0002](docs/adr/0002-capa1-modelos-de-decision.md) | Diferida (2026-10-12) | Jev (TypeSafe) y Laya como alternativa a TF-IDF + LR en la capa 1: no se adoptan durante el cierre del TF; caminos de menor a mayor riesgo para retomarlo |
| [0003](docs/adr/0003-busqueda-hibrida.md) | Diferida (2026-10-12) | Búsqueda híbrida e5 + BM25 (RRF): sin mejora significativa; se re-evalúa después del scraping histórico |

### 15.2 Decisiones de diseño

| Decisión | Motivo |
|---|---|
| `scrape()` como generador | Memoria acotada en scrapers largos |
| Inyección por constructor en scrapers | Tests con `delay=0` y `fecha_limite` controlada |
| Repository como único acceso a `noticias` | Todas las fases comparten un contrato; corte natural si se separan servicios (ADR 0001) |
| `guardar()` devuelve `(GuardarResult, Noticia \| None)` | El llamador decide qué hacer con duplicados |
| PostgreSQL siempre (sin SQLite) | Paridad dev/prod; JSONB, enums, GIN, pgvector |
| pgvector y no una base vectorial aparte | Un solo almacén de datos |
| HNSW en migración propia (`0003`) | Construir el índice después del primer lote de embeddings |
| Deduplicación por URL exacta | Varias notas del mismo hecho se conservan (cobertura mediática) |
| Nombres de víctimas expuestos | Principio de contra-datos (D'Ignazio y Klein; Gómez, 2023) |
| Sección policiales para todos los medios | Criterio unificado, validado con la co-directora |
| Clasificación en dos capas | El ternario no alcanzaba el criterio por falta de positivos (0,653) |
| Umbral 0,45 en capa 1 | Prioriza recall; la capa 2 filtra después |
| Capa 2 con LLM y no con ML | 73 ejemplos no alcanzan para 3 clases (0,683 < 0,90) |
| Capa 2 como segundo filtro (`no_aplica`) | Corrige falsos positivos de la capa 1 en vez de indexarlos |
| Rechazo y duda separados | Antes eran indistinguibles y las procesadas volvían a la cola |
| UFEM solo en `femicidio`/`tentativa` | El LLM inventaba datos en notas que no eran casos (`0008`) |
| `extraer` al final del `ingest` y degradable | El enriquecimiento no debe frenar la ingesta ni el RAG |
| Mismo LLM y proveedor que el chatbot | Una sola dependencia de proveedor (ADR-001 del chatbot Siempre Vivas) |
| Advisory lock en `ingest` | Corridas de cron sin solapamiento |
| MCP en 8001 | Convive con servicios del chatbot en 8000 |
| Generación fuera de femiscraper | El MCP devuelve datos estructurados; el chatbot redacta (`docs/superpowers/specs/2026-05-25-f5-retrieval-eval-design.md`) |

### 15.3 Criterios de alcance de la co-directora

Registrados en la documentación del Trabajo Final (sesión de validación del 12/10) y en
`data/rag_eval_set.yaml` / `docs/eval_retrieval.md`:

- **Hechos ocurridos fuera de Jujuy se excluyen** (cuenta el lugar del hecho, no el del juicio). Se
  aplicó al set de evaluación y, desde el 2026-11-15, la capa 2 marca cada nota relevante con
  `fuera_de_jujuy` (prompt v6): las notas se conservan y el MCP permite excluirlas.
- **La violencia obstétrica entra en el alcance.** Desde el prompt v7 (2026-11-22), la muerte de una
  mujer en su atención obstétrica con denuncia o reclamo de justicia va a duda, para revisión humana.
- **El informe no publica conteos de femicidios** (notas ≠ casos).
- Cobertura judicial de un femicidio confirmado = `femicidio` (decisión del 2026-08-30,
  `docs/capa2-llm.md`).

---

## 16. Limitaciones y trabajo futuro

**Limitaciones conocidas**

1. **Notas, no casos.** No hay resolución de entidades: el sistema no puede contar casos
   (`add-caso-entity`). `consultar_caso` recibe un id de noticia.
2. **La capa 2 no llega al chatbot** (§ 9.2).
3. **Falsos negativos de la capa 1 no medidos:** lo descartado no se revisa (ADR 0002, camino A).
4. **Correcciones humanas sin trazabilidad:** se hacen por SQL y una re-corrida de la capa 2 podría
   pisarlas (`revisar-capa2`).
5. **Evaluación de retrieval con poco poder estadístico:** 23 consultas y una colección de 206
   notas (`docs/eval_retrieval.md` § 9).
6. **Campos UFEM sin evaluación de precisión/recall** (`docs/capa2-llm.md`).
7. **Cobertura temporal despareja entre medios** y subregistro mediático (consultas sin respuesta
   sobre mujeres indígenas y migrantes, `docs/eval_retrieval.md` § 8).
8. **Set de entrenamiento de la capa 1 fuera del repositorio** (§ 7.2).
9. **MCP público sin autenticación:** solo se protege con el límite por IP seudonimizada, que se
   puede eludir cambiando de IP, y el límite vive en memoria, así que se reinicia con el
   contenedor. El chatbot queda exento porque no pasa por Caddy (§ 9.1).
10. **Dependencia de un proveedor LLM externo** que ya cambió su contrato una vez sin aviso.
11. **Imagen `serve` de más de 5 GB** por PyTorch con CUDA.

**Changes OpenSpec activos** (`openspec/changes/`, 2026-11-22)

| Change | Estado | Contenido |
|---|---|---|
| `revisar-capa2` | Fase 1 desplegada el 2026-11-22 (migración `0012`) | `tipo_caso_origen`, `revisiones_capa2`, CLI `revisar-capa2`; la API HTTP para el staff del chatbot queda para una fase 2 |
| `eliminar-embedding-por-nota` | Desplegado el 2026-11-22; falta observar una corrida del cron | Migración `0011` |
| `backfill-historico` | 35/36 tareas | Falta medir la precisión del binario sobre 2021–2024 (etiquetado manual) |
| `add-caso-entity` | Propuesta con diseño y tareas (0/63) | Víctimas en plural, normalización de nombres, `caso_id`, `consultar_caso` por caso |

Los changes completados están en `openspec/changes/archive/` (31 changes).

---

## 17. Dependencias externas

| Sistema | Uso | Autenticación |
|---|---|---|
| 10 medios digitales de Jujuy | Fuente de las noticias | Pública |
| PostgreSQL 16 + pgvector | Persistencia e índice vectorial | `DB_URL` |
| Hugging Face Hub | Descarga de los pesos de e5 (caché en volumen `hf_cache`) | Ninguna |
| OpenCode Go (DeepSeek V4.1 Flash) | Capa 2 | `OPENCODE_GO_API_KEY` |
| VoyageAI / OpenAI | Embeddings alternativos (no usados en producción) | API keys opcionales |
| Chatbot Siempre Vivas | Consumidor del MCP y generador de respuestas | Sin autenticación en el MCP |

---

## 18. Documentos relacionados

Índice completo de `docs/`: [`docs/README.md`](docs/README.md). Guía de instalación y uso:
[`README.md`](README.md). Convenciones para agentes y desarrollo: [`AGENTS.md`](AGENTS.md) /
[`CLAUDE.md`](CLAUDE.md). Specs vigentes: `openspec/specs/`.
