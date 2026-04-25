# Spec: Scraping — Extracción de noticias

**Capacidad:** `scraping`
**Fase TF:** F2
**Estado:** base — validado con co-directora 2026-04-18
**Última actualización:** 2026-04-18

---

## Overview

El módulo de scraping extrae noticias de la sección de policiales de 10 medios digitales de Jujuy,
las limpia, las deduplica por URL y las entrega a la capa de storage para persistencia.

El corpus resultante es el insumo de todas las fases siguientes:
F3 (clasificación NLP), F4 (vectorización), F5 (RAG), F6 (servidor MCP).

**Alcance temporal:** configurable vía `FECHA_LIMITE` (default `2025-01-01`).
**Criterio de sección:** policiales para todos los medios (garantiza comparabilidad del corpus).
**Deduplicación:** por URL exacta — se conservan múltiples artículos del mismo hecho (evolución temporal del caso).

---

## Fuentes validadas

> ⚠️ **Pre-requisito:** las URLs y estructuras HTML deben validarse antes de implementar cada scraper.
> Ver change `validate-sources` en `GUIA-IMPLEMENTACION.md`.

URLs verificadas el 2026-04-19 (change `validate-sources`). Todas responden HTTP 200.

| ID | Medio | URL sección policiales | Referencia | Notas |
|---|---|---|---|---|
| eltribuno | El Tribuno Jujuy | https://www.eltribuno.com/jujuy/policiales | crashscraper | patrón crashscraper aplica |
| portaldelnorte | Portal del Norte | https://portaldelnorte.com/category/policiales | ninguna | reimplementar — sin JSON-LD; paginación posiblemente AJAX |
| elsubmarino | El Submarino | https://elsubmarinojujuy.com.ar/tag/policial/ | crashscraper | dominio corregido (era `elsubmarino.net`) |
| somosjujuy | Somos Jujuy | https://www.somosjujuy.com.ar/policiales/ | crashscraper | dominio corregido (era `somosjujuy.com`) |
| jujuyalmomento | Jujuy al Momento | https://www.jujuyalmomento.com/contenidos/policiales.html | crashscraper | ruta corregida (era `/category/policiales`) |
| pregon | Pregón | https://www.pregon.com.ar/Policial | crashscraper | ruta corregida (era `/category/policiales`) |
| jujuynoticias | Jujuy Noticias | https://jujuynoticias.com.ar/category/policiales | ninguna | reimplementar — selector `a.vw-post-box__link`; paginación posiblemente AJAX |
| todojujuy | Todo Jujuy | https://www.todojujuy.com/policiales | crashscraper | ruta corregida (era `/category/policiales`) |
| quepasajujuy | Qué Pasa Jujuy | https://www.quepasajujuy.com.ar/category/policiales | ninguna | reimplementar — selector `article.item.news.withlink`; sin paginación visible |
| jujuyaldia | Jujuy al Día | https://www.jujuyaldia.com.ar/category/policiales | ninguna | reimplementar — ⚠️ User-Agent browser obligatorio; paginación WP `/page/N/`; JSON-LD vacío |

---

## Estructura de directorios

```
femiscraper/
├── scrapers/
│   ├── __init__.py
│   ├── base.py              # BaseScraper, RawArticle
│   ├── eltribuno.py
│   ├── portaldelnorte.py
│   ├── elsubmarino.py
│   ├── somosjujuy.py
│   ├── jujuyalmomento.py
│   ├── pregon.py
│   ├── jujuynoticias.py
│   ├── todojujuy.py
│   ├── quepasajujuy.py
│   ├── jujuyaldia.py        # User-Agent browser requerido
│   └── runner.py
├── storage/                 # ver specs/storage.md
├── pipeline/
│   ├── __init__.py
│   ├── cleaner.py
│   └── normalizer.py
├── config.py                # Pydantic Settings
└── main.py
tests/
├── conftest.py              # fixtures pytest (sesión DB, HTML samples)
├── fixtures/
│   └── html/                # HTMLs de muestra por medio
└── scrapers/
    ├── test_base.py
    ├── test_eltribuno.py
    └── ...                  # uno por scraper
```

---

## Data Models

### RawArticle

Dato crudo producido por cada scraper antes de persistencia.

```python
# scrapers/base.py
from dataclasses import dataclass
from datetime import date

@dataclass
class RawArticle:
    url: str              # URL canónica — clave de deduplicación
    titulo: str
    contenido: str        # texto limpio (sin HTML)
    contenido_crudo: str  # HTML original — permite reprocesar sin re-scrapear
    fecha: date
    fuente: str           # ID del medio (ej. "eltribuno", "somosjujuy")
```

### Noticia (ORM)

Ver `specs/storage.md`. El modelo tiene columnas adicionales que F3 y F4 completan.
El scraper solo setea los campos del bloque "Contenido".

---

## BaseScraper

**Inyectable** — las configuraciones (fecha límite, delays, User-Agent) vienen por constructor.
No usar atributos de clase como defaults rígidos.

```python
# scrapers/base.py
from abc import ABC, abstractmethod
from datetime import date
from typing import Iterator
import time
import random
import requests

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

class BaseScraper(ABC):

    def __init__(
        self,
        fecha_limite: date,
        delay_articulo: float = 2.0,
        delay_pagina: float = 3.0,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: int = 15,
    ):
        self.fecha_limite = fecha_limite
        self.delay_articulo = delay_articulo
        self.delay_pagina = delay_pagina
        self.user_agent = user_agent
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": user_agent})

    @property
    @abstractmethod
    def fuente(self) -> str:
        """ID canónico del medio — coincide con la columna Noticia.fuente."""

    @abstractmethod
    def scrape(self) -> Iterator[RawArticle]:
        """Yield artículos uno a uno (generator — no acumula en memoria)."""

    def _get(self, url: str) -> str:
        """HTTP GET con retry exponencial. Respeta delay_articulo después del GET."""
        backoffs = [5, 15, 45]   # separado del delay normal para diferenciar fallas de rate limit
        last_error = None
        for backoff in [0] + backoffs:
            if backoff > 0:
                time.sleep(backoff)
            try:
                response = self._session.get(url, timeout=self.timeout)
                response.raise_for_status()
                time.sleep(self.delay_articulo + random.uniform(0, 0.5))   # jitter
                return response.text
            except requests.RequestException as e:
                last_error = e
        raise RuntimeError(f"GET falló tras {len(backoffs)} reintentos: {url}") from last_error
```

**Invariantes:**
- `scrape()` es un **generator** — nunca retorna lista completa
- `scrape()` NUNCA debe yieldear artículos con `fecha < self.fecha_limite`
- El backoff de retry (`5s, 15s, 45s`) es **independiente** del `delay_articulo` (normal entre requests)

---

## ScraperRunner

```python
# scrapers/runner.py
from dataclasses import dataclass

@dataclass
class ScrapeStats:
    fuente: str
    encontrados: int     # total yieldeados por el scraper
    guardados: int       # GuardarResult.GUARDADA
    duplicados: int      # GuardarResult.DUPLICADA
    invalidos: int       # GuardarResult.INVALIDA
    errores: int         # excepciones capturadas

class ScraperRunner:
    def run_one(self, fuente: str) -> ScrapeStats: ...
    def run_all(self) -> list[ScrapeStats]: ...
```

---

## Pipeline de ingesta

```python
# pipeline — scrape → clean → normalize → persist
def ingest(scraper: BaseScraper, repo: NoticiaRepository) -> ScrapeStats:
    stats = ScrapeStats(fuente=scraper.fuente, ...)
    for raw in scraper.scrape():
        stats.encontrados += 1
        raw.contenido = clean_text(raw.contenido_crudo)
        raw.fecha     = normalize_date(raw.fecha)
        result, _     = repo.guardar(raw)
        match result:
            case GuardarResult.GUARDADA:  stats.guardados  += 1
            case GuardarResult.DUPLICADA: stats.duplicados += 1
            case GuardarResult.INVALIDA:  stats.invalidos  += 1
    return stats
```

---

## Requirements (EARS)

### Scraping

**REQ-SCR-01**
WHEN el runner inicia para una fuente,
the system SHALL recorrer la sección de policiales paginando hacia atrás
UNTIL encontrar un artículo con `fecha < fecha_limite`.

**REQ-SCR-02**
BEFORE hacer GET al artículo completo,
the system SHALL verificar si la URL ya existe en la base de datos
AND saltearla si existe (no desperdiciar requests).

**REQ-SCR-03**
WHEN se realiza un GET,
the system SHALL esperar `delay_articulo + jitter(0..0.5s)` segundos antes del siguiente request.

**REQ-SCR-04**
WHERE la fuente es `jujuyaldia`,
the system SHALL usar un User-Agent de browser (Chrome/Firefox) en todos los requests.

**REQ-SCR-05**
WHEN un GET falla con error HTTP o timeout,
the system SHALL reintentar hasta 3 veces con backoff `[5s, 15s, 45s]`
BEFORE levantar `RuntimeError` con la URL fallida.
(El backoff es distinto del `delay_articulo` para diferenciar rate limiting de latencia normal.)

**REQ-SCR-06**
WHEN `scrape()` es llamado,
the system SHALL retornar un `Iterator[RawArticle]` (generator)
AND NO acumular la lista completa en memoria.

### Pipeline

**REQ-PIPE-01**
WHEN se ejecuta el pipeline completo,
the system SHALL procesar los artículos en el orden: scrape → clean → normalize → persist.

**REQ-PIPE-02**
WHEN `clean_text()` procesa el contenido,
the system SHALL eliminar etiquetas HTML residuales, normalizar espacios en blanco
y garantizar encoding UTF-8.

**REQ-PIPE-03**
WHEN `normalize_date()` procesa una fecha,
the system SHALL retornar un objeto `date` estándar independientemente del formato de origen.
IF la fecha no puede parsearse, the system SHALL descartar el artículo y contarlo como inválido.

### Logging

**REQ-LOG-01**
WHEN se completa el scraping de una fuente,
the system SHALL loguear un `ScrapeStats` con: encontrados, guardados, duplicados, inválidos, errores.

**REQ-LOG-02**
WHEN el nivel de log es DEBUG,
the system SHALL registrar el HTML crudo de cada artículo procesado.

### Testing

**REQ-TEST-01**
WHEN se implementa un scraper nuevo,
the system SHALL incluir al menos:
- un test unitario del parsing de un artículo usando HTML snapshot en `tests/fixtures/html/<fuente>/`
- un test unitario del parsing de una página de listado
- un test de integración con la DB real (fixture pytest-postgresql o container)

**REQ-TEST-02**
WHEN el scraper lee un HTML snapshot de fixtures,
the system SHALL producir un `RawArticle` con todos los campos no-nulos (url, titulo, contenido, fecha, fuente).

---

## Configuration

```python
# config.py — Pydantic Settings
from datetime import date
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    FECHA_LIMITE: date = date(2025, 1, 1)
    DB_URL: str   # obligatorio — sin default
    LOG_LEVEL: str = "INFO"
    DELAY_ARTICULO: float = 2.0
    DELAY_PAGINA: float = 3.0

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()
```

**`.env` (sin default para `DB_URL` — forzar decisión explícita):**
```
FECHA_LIMITE=2025-01-01
DB_URL=postgresql://femiscraper:femiscraper@localhost:5432/femiscraper
LOG_LEVEL=INFO
```

---

## Scenarios de validación

**SCENARIO-01: Scraper básico funcional**
GIVEN un scraper configurado para `somosjujuy` con `fecha_limite=date(2025,1,1)`
WHEN se ejecuta `ScraperRunner.run_one("somosjujuy")`
THEN `stats.guardados >= 50`
AND todos los artículos persistidos tienen `url`, `titulo`, `contenido`, `fecha` no nulos
AND `clasificacion = "sin_clasificar"` en todos los registros.

**SCENARIO-02: Deduplicación**
GIVEN 100 artículos ya persistidos de `somosjujuy`
WHEN se ejecuta el mismo scraper por segunda vez
THEN `stats.guardados == 0` y `stats.duplicados > 0`
AND el conteo total de registros no aumenta.

**SCENARIO-03: Artículos del mismo hecho**
GIVEN dos artículos con distinta URL pero sobre el mismo caso
WHEN se ejecuta el pipeline
THEN ambos artículos están persistidos como registros independientes.

**SCENARIO-04: Límite temporal**
GIVEN artículos publicados antes de `fecha_limite`
WHEN el scraper los encuentra al paginar
THEN no son yieldeados y el scraper detiene la paginación hacia atrás.

**SCENARIO-05: Jujuy al Día — User-Agent**
GIVEN la fuente `jujuyaldia` con User-Agent browser
WHEN se realiza cualquier GET
THEN el servidor responde con HTTP 200 (no 403/404 por bot detection).

**SCENARIO-06: Retry con backoff**
GIVEN un endpoint que falla 2 veces y responde OK en el 3er intento
WHEN `_get()` lo invoca
THEN retorna el contenido después de 2 backoffs
AND el tiempo total es aproximadamente `5s + 15s = 20s` (sin contar el GET exitoso).

---

## Out of scope (F2)

- Clasificación femicidio/tentativa/irrelevante → F3
- Extracción NER (víctimas, agresores, lugares) → F3
- Contexto femicida UFEM → F3
- Vectorización / ChromaDB → F4
- Sistema RAG → F5
- Servidor MCP → F6
- Medios nacionales o regionales
- Sitios con paywall o autenticación

---

## Dependencias

| Paquete | Uso |
|---|---|
| `requests` | HTTP GET con Session reutilizable |
| `beautifulsoup4` | Parsing HTML |
| `sqlalchemy` | ORM (ver storage.md) |
| `psycopg[binary]` | driver PostgreSQL |
| `alembic` | migraciones (ver storage.md) |
| `pydantic`, `pydantic-settings` | Config + validación JSONB |
| `loguru` | Logging estructurado |
| `python-dateutil`, `dateparser` | Parsing flexible de fechas (dateparser para fechas en español) |
| `pytest`, `pytest-asyncio`, `pytest-postgresql` | Testing |
| `httpx-mock` o `responses` | Mock de HTTP en tests unitarios |

```toml
# pyproject.toml (fragmento)
[project]
name = "femiscraper"
version = "0.1.0"
requires-python = ">=3.13"
dependencies = [
    "requests>=2.31",
    "beautifulsoup4>=4.12",
    "sqlalchemy>=2.0",
    "psycopg[binary]>=3.1",
    "alembic>=1.13",
    "pydantic>=2.5",
    "pydantic-settings>=2.0",
    "loguru>=0.7",
    "python-dateutil>=2.9",
    "dateparser>=1.2",
]

[dependency-groups]
dev = [
    "pytest>=8.0",
    "pytest-postgresql>=6.0",
    "responses>=0.25",
    "ruff>=0.5",
]
```
