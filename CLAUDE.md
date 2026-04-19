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

## Workflow OpenSpec

Cada feature: `/opsx:propose "<feature>"` → revisar → `/opsx:apply` → `/opsx:archive`.
Ver `openspec/GUIA-IMPLEMENTACION.md` para la secuencia completa de 13 changes.