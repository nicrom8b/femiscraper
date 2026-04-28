# Project Guide — femiscraper

## Project Overview

| Campo | Valor |
|---|---|
| Nombre | femiscraper |
| Versión | 0.1.0 |
| Stack | Python 3.13 + uv + PostgreSQL 16 |
| Tipo | Pipeline batch (no es un servicio HTTP) |
| Workflow | OpenSpec (13 changes) |

---

## Local Development Setup

### Requisito previo

Docker Desktop corriendo (para Postgres).

### Setup inicial (una vez)

```bash
uv sync                        # Instala dependencias (lee pyproject.toml + uv.lock)
cp .env.example .env           # Configura variables locales
docker compose up -d postgres  # Levanta PostgreSQL 16 en localhost:5432
uv run alembic upgrade head    # Crea schema inicial
```

### Verificar que todo funciona

```bash
uv run pytest tests/storage/ -v                    # Tests de storage contra Postgres real
uv run pytest tests/scrapers/ -v -m "not integration"  # Tests unitarios (sin Postgres)
```

---

## Development Commands

### Correr código

```bash
# Scraper individual (cuando esté implementado main.py)
uv run python -m femiscraper.main scrape --fuente eltribuno

# Script de validación de fuentes
uv run python scripts/validate_sources.py
```

### Tests

```bash
uv run pytest                                        # Suite completa
uv run pytest tests/scrapers/ -v                     # Solo scrapers
uv run pytest tests/storage/ -v                      # Solo storage
uv run pytest -v -m "not integration"                # Sin tests que necesitan Postgres
uv run pytest tests/scrapers/test_eltribuno.py -v    # Un archivo específico
```

Los tests de integración (`@pytest.mark.integration`) requieren `docker compose up -d postgres`.

### Lint

```bash
uv run ruff check femiscraper/ tests/               # Verificar
uv run ruff check --fix femiscraper/ tests/         # Auto-fix
```

### Migraciones Alembic

```bash
uv run alembic upgrade head                          # Aplicar migraciones pendientes
uv run alembic downgrade -1                          # Rollback una migración
uv run alembic check                                 # Verificar que models.py == schema actual
uv run alembic revision --autogenerate -m "descripcion"  # Generar migración desde models.py
```

Siempre usar migraciones para cambios de schema. Nunca `Base.metadata.create_all()`.

### Docker

```bash
docker compose up -d postgres           # Solo Postgres (desarrollo normal)
docker compose build                    # Construir imagen de la app
docker compose run --rm app python -m femiscraper.main --help  # Validar imagen
```

---

## Environment Variables

Definidas en `.env` (copiar de `.env.example`):

| Variable | Requerida | Default | Descripción |
|---|---|---|---|
| `DB_URL` | Sí | — | `postgresql+psycopg://femiscraper:femiscraper@localhost:5432/femiscraper` |
| `FECHA_LIMITE` | No | `2025-01-01` | Artículos anteriores a esta fecha son ignorados |
| `LOG_LEVEL` | No | `INFO` | `DEBUG` activa SQL echo en SQLAlchemy |
| `DELAY_ARTICULO` | No | `2.0` | Segundos de espera entre artículos (para no saturar los sitios) |
| `DELAY_PAGINA` | No | `3.0` | Segundos de espera entre páginas del listado |

Leídas con `pydantic-settings` desde `femiscraper/config.py`. El objeto `settings` es un singleton importable.

---

## Core Services

### `femiscraper/config.py`
Singleton `settings` con todas las variables de entorno. Importar desde cualquier módulo.

### `femiscraper/scrapers/base.py`
- `RawArticle`: dataclass de transferencia entre scraper y storage
- `BaseScraper`: ABC con `_get()`, retry backoff, delays automáticos

### `femiscraper/scrapers/eltribuno.py`
- `ElTribunoScraper`: scraper completo de eltribuno.com/jujuy/policiales
- SSL deshabilitado (`session.verify = False`) — el sitio usa cert auto-firmado
- Normaliza URLs: hrefs sin `/jujuy/` reciben el prefijo antes del `urljoin`

### `femiscraper/storage/db.py`
- `engine`: SQLAlchemy engine con pool (5 conexiones, 10 overflow)
- `SessionLocal`: factory de sesiones
- `get_session()`: context manager con `yield` para inyección de dependencia

### `femiscraper/storage/models.py`
- `Noticia`: ORM model completo (32 columnas, fases F2–F4)

### `femiscraper/storage/repository.py`
- `NoticiaRepository(session)`: todos los accesos a DB pasan por aquí
- `GuardarResult`: enum `GUARDADA | DUPLICADA | INVALIDA`

### `femiscraper/storage/schemas.py`
- `Victima`, `Agresor`, `Lugar`: Pydantic models para validar JSONB antes de persistir

---

## Database Schema

Ver [ARCHITECTURE.md](ARCHITECTURE.md#modelo-noticia-32-columnas) para el schema completo.

Schema aplicado vía Alembic, migration `0001_initial.py`:
- Tabla `noticias` (32 columnas)
- 3 ENUMs nativos de PostgreSQL: `clasificacion_enum`, `contexto_femicida_enum`, `estado_judicial_enum`
- 7 índices incluyendo GIN sobre JSONB

---

## Testing Strategy

### Organización

```
tests/
├── conftest.py          # Fixtures compartidas: db_session, make_raw_article
├── scrapers/
│   └── test_eltribuno.py  # 7 tests: 6 unitarios + 1 integración
└── storage/
    └── test_repository.py  # 5 tests de integración
```

### Fixtures clave

- `db_session` (scope=function): sesión Postgres real con rollback automático al final de cada test
- `make_raw_article`: factory que genera `RawArticle` con defaults sobreescribibles

### Patrones de test

**Test unitario con fixture HTML:**
```python
def test_links_listado_con_fixture(scraper):
    html = (FIXTURES / "listado.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    links = scraper._links_listado(soup)
    assert len(links) > 0
```

**Test unitario con mock:**
```python
with patch.object(scraper, "_get", side_effect=[listado_html, articulo_html]):
    results = list(scraper.scrape())
```

**Test de integración:**
```python
@pytest.mark.integration
def test_integracion_guardar_articulo(db_session):
    repo = NoticiaRepository(session=db_session)
    result, noticia = repo.guardar(raw)
    assert result == GuardarResult.GUARDADA
```

### Snapshots HTML

`tests/fixtures/html/<fuente>/listado.html` — capturados con `scripts/validate_sources.py`.  
Permiten tests unitarios sin dependencia de internet.

---

## Code Patterns

### Generator pattern (obligatorio en scrapers)

```python
def scrape(self, repo=None) -> Iterator[RawArticle]:
    for url in links:
        yield self._parsear_articulo(url, html, fecha)
```

Nunca acumular artículos en lista. El caller decide cuándo consumir.

### Constructor injection

```python
# En tests:
scraper = ElTribunoScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)

# En producción:
scraper = ElTribunoScraper(fecha_limite=settings.FECHA_LIMITE)
```

### Resultado explícito del repositorio

```python
result, noticia = repo.guardar(raw)
if result == GuardarResult.GUARDADA:
    ...
elif result == GuardarResult.DUPLICADA:
    ...
```

Nunca lanzar excepción para duplicados — son condición normal del pipeline.

### Fecha límite como invariante

El scraper hace `return` (no `break`) cuando encuentra `fecha < self.fecha_limite`.  
Esto detiene el generator completo, incluyendo la paginación.

---

## OpenSpec Workflow

Cada feature sigue el ciclo:

```
/openspec-propose "<feature>"   → genera proposal.md + design.md + tasks.md
/openspec-apply-change          → implementa tareas del tasks.md
/openspec-verify-change         → verifica implementación contra artifacts
/openspec-archive-change        → mueve a openspec/changes/archive/YYYY-MM-DD-<name>/
```

Changes archivados viven en `openspec/changes/archive/` y no deben eliminarse.  
Ver `openspec/GUIA-IMPLEMENTACION.md` para la secuencia completa de 13 changes.

---

## Error Handling

`BaseScraper._get()` maneja errores de red con retry:
- 3 reintentos con backoff `[5s, 15s, 45s]`
- Lanza `RuntimeError` después del tercer reintento fallido
- HTTP 4xx/5xx → `raise_for_status()` cuenta como error y entra al retry

El caller (pipeline) decide si continuar con el siguiente artículo o abortar.

---

## AI Assistant Guidelines

Este proyecto usa Claude Code con el skill `openspec-apply-change` como herramienta principal de implementación.

**Convenciones que el AI debe respetar:**

1. **`uv run` siempre** — nunca activar el venv manualmente ni usar `python` directo
2. **Generators en scrapers** — `scrape()` siempre con `yield`, nunca retorna lista
3. **Alembic para schema** — cualquier cambio en `models.py` requiere `alembic revision --autogenerate`
4. **Postgres real en tests** — no mockear la DB; `db_session` con rollback es suficientemente rápido
5. **Specs antes de código** — antes de implementar un scraper nuevo, leer `openspec/references/crashscraper-patterns.md` y el snapshot HTML en `tests/fixtures/html/<fuente>/listado.html`
6. **Constructor injection** — pasar `delay_articulo=0, delay_pagina=0` en tests de scraping
7. **Nombres de víctimas se exponen** — es una decisión metodológica deliberada, no un error
8. **Sin `main.py` aún** — el módulo CLI no está implementado; usar scripts inline para pruebas manuales
