# femiscraper

Prototipo de sistema RAG+MCP para extracción de noticias sobre femicidios en Jujuy.

**Trabajo Final** — Ingeniería Informática, UNJu.
- Alumno: Jorge Justino Riera (LU 5575)
- Director: Dr. José Federico Medrano
- Co-directora: Dra. Carina Elizabeth Gomez
- Período: abril–julio 2026
- Basado en la tesis doctoral Gómez (2023) — metodología de contra-datos

## Specs del proyecto (leer antes de cualquier tarea)

- `openspec/specs/scraping.md` — contratos, interfaces, requisitos EARS
- `openspec/specs/storage.md` — modelo Noticia, Repository, Alembic
- `openspec/references/crashscraper-patterns.md` — patrones HTML ya documentados
- `openspec/GUIA-IMPLEMENTACION.md` — secuencia de changes

## Stack

- Python 3.13 · uv · Docker · PostgreSQL 16 · Alembic · pytest · OpenSpec
- No usamos SQLite (ni en dev) — Postgres siempre, para dev/prod parity

## Decisiones clave

- Sección **policiales** para todos los medios (criterio unificado, validado co-directora)
- Deduplicación por URL exacta — conservar múltiples artículos del mismo hecho
- `FECHA_LIMITE = 2025-01-01` (inyectable por constructor en cada scraper)
- `scrape()` es un **generator** (yield), nunca acumula en lista
- Los nombres de víctimas **SE EXPONEN** — principio contra-datos (D'Ignazio / Gómez 2023 p.69)
- `Repository.guardar()` retorna `tuple[GuardarResult, Noticia | None]`
- Cambios de schema → siempre vía migración Alembic, nunca `create_all()`

## Medios con referencia HTML (crashscraper-patterns.md)

El Tribuno · Somos Jujuy · Jujuy al Momento · El Submarino · Pregón · Todo Jujuy
⚠️ Verificar que los dominios y estructura HTML siguen siendo los mismos (change validate-sources)

## Medios sin referencia (implementar desde cero)

Portal del Norte · Jujuy Noticias · Qué Pasa Jujuy · Jujuy al Día (⚠️ User-Agent browser obligatorio)

## Cómo trabajar con el proyecto

### Requisito previo

```bash
docker compose up -d postgres   # Postgres en localhost:5432
```

### Primer setup (una vez)

```bash
uv sync                          # instala dependencias
cp .env.example .env             # configuración local
uv run alembic upgrade head      # crea tabla noticias + enums + índices
```

### Desarrollo diario

```bash
# Código Python — iterar rápido en el host:
uv run python -m femiscraper.main scrape --fuente somosjujuy

# Tests:
uv run pytest                    # suite completa
uv run pytest tests/storage/ -v  # solo storage

# Lint:
uv run ruff check femiscraper/ tests/

# Verificar schema en sync con models.py:
uv run alembic check
```

### Migraciones de schema

```bash
# Generar migración tras cambiar models.py:
uv run alembic revision --autogenerate -m "descripcion"

# Aplicar:
uv run alembic upgrade head

# Rollback:
uv run alembic downgrade -1
```

### Build Docker (validación pre-archive)

```bash
docker compose build
docker compose run --rm app python -m femiscraper.main --help
```

### Nota: `uv run` vs Docker

- **Desarrollo:** código Python con `uv run` en el host, Postgres en Docker
- **Validación final:** `docker compose` completo antes de archivar un change

## Convenciones de Git

- **Nunca** agregar `Co-Authored-By: Claude` ni ninguna línea de co-autoría en los commits.

## Workflow OpenSpec

Cada feature: `/openspec-propose "<feature>"` → revisar → `/openspec-apply-change` → `/openspec-archive-change`.
Ver `openspec/GUIA-IMPLEMENTACION.md` para la secuencia completa de 13 changes.