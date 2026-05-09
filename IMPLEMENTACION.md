# Estado de implementación — femiscraper

**Trabajo Final** — Ingeniería Informática, UNJu  
Alumno: Jorge Justino Riera (LU 5575) · Período: abril–julio 2026

---

## Stack

| Componente | Tecnología |
|---|---|
| Lenguaje | Python 3.13 |
| Gestor de dependencias | uv |
| Base de datos | PostgreSQL 16 (Docker) |
| ORM / migraciones | SQLAlchemy 2 + Alembic |
| Parsing HTML | BeautifulSoup 4 |
| HTTP | requests + sessions |
| Tests | pytest 9 + responses (mocks HTTP) |
| Lint | ruff |
| Contenedor | Docker Compose |

---

## Capa de infraestructura

### `femiscraper/scrapers/base.py` — `BaseScraper`

Clase base abstracta que todos los scrapers heredan.

- `DEFAULT_USER_AGENT`: Chrome 120 en macOS — usado por defecto en todos los requests
- Sesión `requests.Session` con UA browser configurado en construcción
- `_get(url)`: GET con reintentos exponenciales (`[5s, 15s, 45s]`)
- `delay_articulo` / `delay_pagina`: delays configurables (default 2s / 3s)
- `fecha_limite`: corte temporal inyectable por constructor
- `scrape()` es un **generator** (`yield`) — nunca acumula en memoria

### `femiscraper/storage/`

| Archivo | Responsabilidad |
|---|---|
| `models.py` | Modelo `Noticia` (SQLAlchemy) |
| `repository.py` | `NoticiaRepository` — CRUD + queries |
| `schemas.py` | Schemas Pydantic para validación |
| `db.py` | Engine / Session factory |

#### Modelo `Noticia` — campos principales

| Campo | Tipo | Descripción |
|---|---|---|
| `url` | String(512) UNIQUE | Clave de deduplicación |
| `fuente` | String(100) | ID del medio |
| `titulo` | String(512) | Título del artículo |
| `contenido` | Text | Texto plano extraído |
| `contenido_crudo` | Text | HTML original del cuerpo |
| `fecha` | Date | Fecha de publicación |
| `fecha_scraping` | DateTime | Timestamp de ingesta |
| `clasificacion` | Enum | `femicidio`, `tentativa`, `abuso`, … |
| `victimas` | JSONB | Nombres de víctimas (contra-datos) |
| `departamento` | String | Departamento de Jujuy |
| `estado_judicial` | Enum | `imputado`, `condenado`, … |
| `victima_menor/trans/migrante/…` | Boolean | Interseccionalidad |
| `chroma_id` / `embeddings_ok` | — | Pipeline RAG (F4) |

#### `NoticiaRepository`

```python
existe(url)                          # deduplicación antes de GET
guardar(articulo) -> (GuardarResult, Noticia | None)
sin_clasificar() -> Iterator[Noticia]
actualizar_clasificacion(...)
actualizar_entidades(...)
sin_embedding() -> Iterator[Noticia]
marcar_embedding_ok(id, chroma_id)
femicidios_confirmados() -> list[Noticia]
buscar_texto(termino) -> list[Noticia]
por_fuente / por_departamento / por_rango_fechas
```

### Migraciones Alembic

Setup completo: tabla `noticias`, enums PostgreSQL, índices en `fecha`, `clasificacion`, `fuente`, `departamento`, GIN en `victimas`.

---

## Scrapers implementados

### Resumen

| Fuente | Clase | URL base | Estrategia | Fecha | cert |
|---|---|---|---|---|---|
| El Tribuno | `ElTribunoScraper` | eltribuno.com/jujuy/policiales | HTML paginado | JSON-LD | SSL |
| Somos Jujuy | `SomosJujuyScraper` | somosjujuy.com.ar | HTML paginado | JSON-LD | SSL |
| Jujuy al Momento | `JujuyAlMomentoScraper` | jujuyalmomento.com | HTML paginado | JSON-LD | SSL |
| El Submarino | `ElSubmarinoScraper` | elsubmarinojujuy.com.ar | `/tag/policial/` paginado | en listado | SSL |
| Pregón | `PregonScraper` | pregon.com.ar/Policial | AJAX (`CalledConsultasExternas.php`) | `dd/MM/yyyy` en HTML | SSL |
| Todo Jujuy | `TodoJujuyScraper` | todojujuy.com | Paginación numérica | texto español en HTML | SSL |
| Qué Pasa Jujuy | `QuePasaJujuyScraper` | quepasajujuy.com.ar | `?page=N` | texto español en HTML | SSL |
| Jujuy Noticias | `JujuyNoticiasScraper` | jujuynoticias.com.ar | **WP REST API** `/wp-json/wp/v2/posts` | campo `date` JSON | SSL |
| Portal del Norte | `PortalDelNorteScraper` | portaldelnorte.com | `/page/N/` (WP) | `time[datetime]` | SSL |
| Jujuy al Día | `JujuyAlDiaScraper` | jujuyaldia.com.ar | `/page/N/` (WP) | URL `/YYYY/MM/DD/` | SSL |

> Todos los scrapers tienen `self._session.verify = False` — los 10 medios usan certificados SSL auto-firmados o con cadena inválida.

---

### Detalle por scraper

#### El Tribuno (`eltribuno`)
- Sección `/jujuy/policiales`, paginación HTML
- Fecha extraída de JSON-LD (`datePublished`)
- Contenido en selector específico del tema propietario

#### Somos Jujuy (`somosjujuy`)
- Paginación por contenido duplicado (detecta fin de resultados)
- Fecha en JSON-LD
- Fixture capturado: `listado.html` + `articulo.html`

#### Jujuy al Momento (`jujuyalmomento`)
- URL base: `/contenidos/policiales.html`
- Paginación con `_url_pagina(n)`
- Fecha en JSON-LD; fallback a `_parsear_json_ld`

#### El Submarino (`elsubmarino`)
- Usa tag `/tag/policial/` en lugar de `/category/`
- Fecha extraída del listado (no del artículo) — evita GET innecesario
- `_links_y_fechas_listado()` retorna `list[tuple[str, date | None]]`

#### Pregón (`pregon`)
- Paginación vía **AJAX** a `CalledConsultasExternas.php`
- Headers AJAX específicos requeridos (`X-Requested-With`, `Referer`)
- Fecha en formato `dd/MM/yyyy` en HTML

#### Todo Jujuy (`todojujuy`)
- Paginación numérica estándar `/page/N/`
- Fecha en texto español (`"19 de abril de 2026"`) — `_parsear_fecha()`

#### Qué Pasa Jujuy (`quepasajujuy`)
- Paginación con query string `?page=N`
- Fecha en texto español abreviado (`"19 Abr 2026"`) — `_parsear_fecha()`

#### Jujuy Noticias (`jujuynoticias`)
- **Sin scraping HTML del listado** — usa WP REST API directamente
- `GET /wp-json/wp/v2/posts?search=policial&per_page=100&page=N`
- Fecha y metadata desde JSON; HTML del artículo para contenido limpio
- ~134 artículos disponibles vía API

#### Portal del Norte (`portaldelnorte`)
- Tema MVP WordPress — selector `div.mvp-post-add-story`
- Fecha en `<time datetime="...">` del artículo
- Contenido en `div.mvp-post-soc-in`

#### Jujuy al Día (`jujuyaldia`)
- Tema Smart Mag WordPress — selector `article.l-post.small-post`
- **Fecha extraída de la URL** (`/YYYY/MM/DD/slug/`) — JSON-LD vacío
- Artículos protegidos por Cloudflare en producción; scraping posible con UA browser + `verify=False`
- Verificación de fecha antes de GET al artículo (optimización de requests)

---

## Tests

### Cobertura total: 59 tests · 100% pass

| Módulo | Tests | Estrategia |
|---|---|---|
| `test_eltribuno` | unitarios + integración | fixture HTML + `responses` mock |
| `test_somosjujuy` | unitarios + integración | fixture HTML + `responses` mock |
| `test_jujuyalmomento` | unitarios + integración | fixture HTML + `responses` mock |
| `test_elsubmarino` | unitarios + integración | fixture HTML + `responses` mock |
| `test_pregon` | unitarios + integración | fixture HTML + `responses` mock |
| `test_todojujuy` | unitarios + integración | fixture HTML + `responses` mock |
| `test_quepasajujuy` | unitarios + integración | fixture HTML + `responses` mock |
| `test_jujuynoticias` | unitarios + integración | fixture HTML + `responses` mock |
| `test_portaldelnorte` | unitarios + integración | fixture HTML + `responses` mock |
| `test_jujuyaldia` | unitarios + integración | fixture HTML + `responses` mock |
| `test_repository` | integración real | PostgreSQL real vía `db_session` |

Cada test de integración verifica:
- Persistencia exitosa (`GuardarResult.GUARDADA`)
- Deduplicación por URL (`GuardarResult.DUPLICADA`)
- User-Agent browser presente en los requests

---

## Convenciones implementadas

- `scrape()` es siempre un generator (`yield`) — REQ-SCR-01
- `repo.existe(url)` verificado antes de cada GET al artículo — REQ-SCR-02
- `FECHA_LIMITE = 2025-01-01` inyectable por constructor — REQ-SCR-03
- User-Agent browser en todos los scrapers — REQ-SCR-04
- Deduplicación por URL exacta (múltiples artículos del mismo hecho permitidos)
- Nombres de víctimas expuestos — principio contra-datos (Gómez 2023 / D'Ignazio)

---

## Changes archivados (OpenSpec)

| Change | Fecha archivo | Descripción |
|---|---|---|
| `validate-sources` | 2026-04-19 | Validación de URLs y estructura HTML de los 10 medios |
| `add-core-infrastructure` | 2026-04-25 | `BaseScraper`, storage layer, Alembic, Docker |
| `add-eltribuno-scraper` | 2026-04-27 | Primer scraper con referencia en crashscraper-patterns |
| `add-somosjujuy-scraper` | 2026-05-02 | — |
| `add-elsubmarino-scraper` | 2026-05-02 | — |
| `add-jujuyalmomento-scraper` | 2026-05-02 | — |
| `add-pregon-scraper` | 2026-05-02 | Paginación AJAX |
| `add-todojujuy-scraper` | 2026-05-03 | — |
| `add-quepasajujuy-scraper` | 2026-05-03 | — |
| `add-jujuynoticias-scraper` | 2026-05-03 | WP REST API |
| `add-portaldelnorte-scraper` | 2026-05-03 | — |
| `add-jujuyaldia-scraper` | 2026-05-03 | Fecha desde URL, Cloudflare |

---

## Próximos changes (GUIA-IMPLEMENTACION.md)

Según `openspec/GUIA-IMPLEMENTACION.md`, los changes pendientes son:

- `add-pipeline` — orquestador que invoca todos los scrapers y persiste
- `add-classifier` — clasificación automática con Claude API
- `add-ner` — extracción de entidades (víctimas, departamento, agresor)
- `add-embeddings` — generación de embeddings para ChromaDB
- `add-mcp-server` — servidor MCP para acceso RAG desde Claude
