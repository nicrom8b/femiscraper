## Context

Los 10 scrapers están implementados y testeados individualmente. `NoticiaRepository.guardar()` ya funciona con deduplicación por URL. Falta el componente que los une: orquestación, limpieza de datos, normalización de fechas y CLI operativa.

La arquitectura existente es:
- `BaseScraper` → `RawArticle` (url, titulo, contenido, contenido_crudo, fecha, fuente)
- `NoticiaRepository.guardar(articulo)` → `tuple[GuardarResult, Noticia | None]`
- `GuardarResult`: GUARDADA / DUPLICADA / INVALIDA

## Goals / Non-Goals

**Goals:**
- `ScraperRunner` como punto de entrada único para ejecutar 1..N scrapers
- `clean_text()` que elimine HTML residual y normalice encoding antes de persistir
- `normalize_date()` que estandarice formatos de fecha divergentes entre fuentes
- CLI `python -m femiscraper.main` con comandos `scrape` y `stats`
- `ScrapeStats` por medio: conteo de guardadas / duplicadas / inválidas

**Non-Goals:**
- Scraping paralelo / concurrente (fuera de scope F2)
- Scheduler o cron (fuera de scope F2)
- Reintentos a nivel runner (ya están en `BaseScraper._get()`)
- Cambios de schema o nuevas migraciones Alembic

## Decisions

**D1: ScraperRunner recibe lista de scrapers ya instanciados (no factory)**

Alternativa: runner crea las instancias internamente. Problema: acopla runner con cada constructor y hace tests más difíciles. Inyectar instancias permite testear runner con mocks sin cambiar la lógica de instanciación.

**D2: clean_text() y normalize_date() son funciones puras, no métodos de clase**

Alternativa: clase `Pipeline`. Innecesario — no hay estado. Funciones puras son más fáciles de testear y componer.

**D3: normalize_date() recibe fecha ya como `date` (no string)**

`RawArticle.fecha` ya es `date` (los scrapers lo parsean). `normalize_date()` solo valida que sea `>= FECHA_LIMITE` y la retorna. Si es `None` o anterior al límite → retorna `None` y el runner la cuenta como inválida.

**D4: ScrapeStats es dataclass, logging vía `logging` estándar**

No se introduce ninguna dependencia nueva. Un `dataclass` simple con campos `guardadas`, `duplicadas`, `invalidas` es suficiente para F2. El runner loguea al terminar cada fuente.

**D5: CLI con `argparse` (no Click ni Typer)**

Scope pequeño (2 comandos). Evitar nueva dependencia. `argparse` es stdlib.

**D6: Sesión SQLAlchemy abierta por ejecución (no por artículo)**

Abrir/cerrar sesión por artículo sería ineficiente. El runner abre una sesión al inicio, la pasa al `NoticiaRepository`, y la cierra al terminar (o en error). Compatibilidad con el contexto existente (`get_session()` en `storage/database.py`).

## Risks / Trade-offs

- [Riesgo: fallo de un scraper detiene toda la corrida `--all`] → Mitigación: runner envuelve cada scraper en try/except; errores se loguean y se continúa con el siguiente.
- [Riesgo: HTML residual en `contenido` no capturado por `clean_text()`] → Mitigación: usar `BeautifulSoup` o regex conservador; aceptable dejar texto ligeramente sucio en F2, F3 normalizará más.
- [Trade-off: `normalize_date()` trivial en F2] → Con scrapers que ya retornan `date`, la función es casi un pass-through. Su valor está en centralizar validación de `FECHA_LIMITE` y facilitar extensión en F3.
