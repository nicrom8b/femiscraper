# Architecture — femiscraper

## Application Overview

**femiscraper** es un pipeline de scraping + almacenamiento diseñado para extraer noticias de la sección _policiales_ de 10 medios digitales de Jujuy, normalizar los artículos y persistirlos en PostgreSQL para su posterior clasificación, extracción de entidades y consulta vía RAG/MCP.

No es un servicio HTTP. Es un proceso batch que corre bajo `uv run` (desarrollo) o `docker compose` (validación final). No tiene health endpoints porque no se despliega en ningún cluster de Kubernetes.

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
| Tests | pytest + pytest-postgresql | ≥9.0 / ≥8.0 |
| Lint | ruff | ≥0.15 |
| Contenedores | Docker + docker-compose | — |

---

## Project Structure

```
femiscraper/
├── femiscraper/
│   ├── config.py          # Settings via pydantic-settings (FECHA_LIMITE, DB_URL, delays)
│   ├── scrapers/
│   │   ├── base.py        # BaseScraper (ABC) + RawArticle dataclass
│   │   ├── eltribuno.py   # ElTribunoScraper — implementado
│   │   └── __init__.py    # Exports de scrapers disponibles
│   ├── storage/
│   │   ├── db.py          # SQLAlchemy engine + SessionLocal + get_session()
│   │   ├── models.py      # Noticia ORM model (32 columnas)
│   │   ├── repository.py  # NoticiaRepository + GuardarResult enum
│   │   └── schemas.py     # Pydantic schemas para JSONB (Victima, Agresor, Lugar)
│   └── pipeline/          # Futuro: ScraperRunner + clasificación + embeddings
├── alembic/
│   ├── env.py             # Lee DB_URL desde settings (no alembic.ini)
│   └── versions/
│       └── 0001_initial.py  # Schema inicial: tabla noticias + 3 enums + 7 índices
├── tests/
│   ├── conftest.py        # Fixtures: db_session (rollback), make_raw_article factory
│   ├── scrapers/          # Tests unitarios por scraper con fixtures HTML
│   ├── storage/           # Tests de repositorio contra Postgres real
│   └── fixtures/html/     # Snapshots HTML por fuente (listado.html, articulo.html)
├── scripts/
│   └── validate_sources.py  # Validación standalone de 10 fuentes (sin imports femiscraper)
├── openspec/
│   ├── specs/             # scraping.md, storage.md, source-validation/spec.md
│   ├── references/        # crashscraper-patterns.md (patrones HTML documentados)
│   ├── changes/           # Changes activos (en implementación)
│   └── archive/           # Changes completados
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
    contenido: str        # Texto plano extraído de <p>
    contenido_crudo: str  # HTML del <article>
    fecha: date
    fuente: str           # ID canónico del medio
```

### BaseScraper (ABC)

Clase base abstracta en `femiscraper/scrapers/base.py`:

- **Constructor**: `fecha_limite`, `delay_articulo`, `delay_pagina`, `user_agent`, `timeout`
- **Abstract property**: `fuente` — ID canónico (e.g. `"eltribuno"`)
- **Abstract method**: `scrape(repo=None) -> Iterator[RawArticle]` — generator, nunca lista
- **`_get(url)`**: HTTP GET con retry backoff `[5s, 15s, 45s]` + jitter aleatorio; aplica `delay_articulo` automáticamente

### Scrapers implementados

| Scraper | Fuente | Estado | Notas |
|---|---|---|---|
| `ElTribunoScraper` | eltribuno | ✓ Completo | SSL deshabilitado (cert auto-firmado); URLs con prefijo `/jujuy` |

### Scrapers pendientes (9)

Somos Jujuy · Jujuy al Momento · El Submarino · Pregón · Todo Jujuy · Portal del Norte · Jujuy Noticias · Qué Pasa Jujuy · Jujuy al Día

Patrones HTML documentados en `openspec/references/crashscraper-patterns.md`.

### Comportamiento del scraper

1. Fetch listado de policiales (paginado)
2. Extraer URLs de artículos con `_links_listado(soup)`
3. Para cada URL:
   - Extraer fecha del slug (`YYYY-M-D-HH-MM-SS-...`)
   - Si `fecha < fecha_limite` → `return` (detiene paginación)
   - Si `repo.existe(url)` → `continue` (dedup antes del GET)
   - Fetch HTML del artículo
   - `yield _parsear_articulo(url, html, fecha)`
4. Si página sin artículos → `break`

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
| Columna | Tipo |
|---|---|
| `chroma_id` | VARCHAR(100) (nullable) |
| `embeddings_ok` | BOOLEAN (default: false) |

**Índices (7)**
- `idx_fecha` — DATE
- `idx_clasificacion` — ENUM
- `idx_fuente` — VARCHAR
- `idx_departamento` — VARCHAR
- `idx_victimas_gin` — GIN sobre JSONB `victimas`
- `idx_agresores_gin` — GIN sobre JSONB `agresores`
- `idx_embeddings_ok` — BOOLEAN

### Repository (`NoticiaRepository`)

Métodos implementados agrupados por fase del pipeline:

| Método | Fase | Descripción |
|---|---|---|
| `existe(url)` | F2 | Verifica si URL ya está en DB |
| `guardar(raw)` | F2 | Persiste artículo; retorna `(GuardarResult, Noticia \| None)` |
| `sin_clasificar()` | F3 | Iterator de noticias sin clasificar |
| `actualizar_clasificacion(...)` | F3 | Actualiza clasificación + score |
| `actualizar_entidades(...)` | F3 | Actualiza victimas/agresores/lugares (JSONB) |
| `actualizar_contexto_ufem(...)` | F3 | Actualiza contexto UFEM completo |
| `sin_embedding()` | F4 | Iterator de noticias sin embedding |
| `marcar_embedding_ok(...)` | F4 | Marca chroma_id + embeddings_ok |
| `por_fuente(fuente)` | F5/F6 | Filtro por medio |
| `por_departamento(dep)` | F5/F6 | Filtro por departamento |
| `por_rango_fechas(desde, hasta)` | F5/F6 | Filtro temporal |
| `femicidios_confirmados()` | F5/F6 | Solo clasificacion = femicidio |
| `buscar_texto(query)` | F5/F6 | Búsqueda textual simple |

`GuardarResult` enum: `GUARDADA`, `DUPLICADA`, `INVALIDA`

### Migraciones

Gestionadas con Alembic. `alembic/env.py` lee `DB_URL` desde `femiscraper.config.settings`.  
Nunca usar `Base.metadata.create_all()` — siempre `alembic upgrade head`.

---

## Configuration

`femiscraper/config.py` via `pydantic-settings` (lee `.env`):

| Variable | Tipo | Default | Descripción |
|---|---|---|---|
| `DB_URL` | str | — | URL de conexión PostgreSQL (requerida) |
| `FECHA_LIMITE` | date | `2025-01-01` | Corte temporal para scraping |
| `LOG_LEVEL` | str | `INFO` | Nivel de logging (loguru) |
| `DELAY_ARTICULO` | float | `2.0` | Segundos entre artículos |
| `DELAY_PAGINA` | float | `3.0` | Segundos entre páginas del listado |

---

## Design Decisions

| Decisión | Motivo |
|---|---|
| Generators en `scrape()` | No acumula artículos en memoria; soporta scrapers con cientos de páginas |
| Constructor injection en scrapers | Testabilidad: `delay=0` en tests, `fecha_limite` inyectable por prueba |
| Repository pattern | Desacopla lógica de negocio de SQLAlchemy; facilita mock en tests |
| `guardar()` retorna tuple explícita | Evita excepciones silenciosas; el caller decide cómo manejar duplicados |
| PostgreSQL siempre (no SQLite) | Dev/prod parity; GIN indexes, JSONB y ENUMs nativos de PG |
| Alembic desde el inicio | Schema evolucionable sin pérdida de datos |
| Dedup por URL exacta | Un hecho puede generar múltiples artículos; todos se preservan |
| Nombres de víctimas expuestos | Principio contra-datos (D'Ignazio / Gómez 2023 p.69) |
| Sección policiales para todos los medios | Criterio unificado; validado por co-directora |

---

## External Dependencies

| Sistema externo | Propósito | Autenticación |
|---|---|---|
| 10 medios digitales de Jujuy | Fuentes de scraping | Ninguna (acceso público) |
| PostgreSQL 16 | Persistencia | DB_URL con usuario/contraseña |

No hay APIs de terceros, queues, ni servicios cloud en la fase F2.
