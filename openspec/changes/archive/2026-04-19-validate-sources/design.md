## Context

Este change se ejecuta al inicio de la fase F2, antes de `add-core-infrastructure` y antes de cualquier `add-<fuente>-scraper`. La motivación está en `proposal.md` y en `openspec/GUIA-IMPLEMENTACION.md §1`: la referencia `crashscraper-patterns.md` refleja un relevamiento del 2026-04-18 sobre CrashScraper, que usa dominios distintos a los listados en `specs/scraping.md`. La tabla de divergencias ya documentada en `crashscraper-patterns.md` (El Tribuno `eltribunodejujuy.com` vs `eltribuno.com/jujuy`; El Submarino `elsubmarinojujuy.com.ar` vs `elsubmarino.net`; Jujuy al Momento `.../contenidos/policiales.html` vs `/category/policiales`; etc.) es exactamente lo que necesita verificación empírica.

El script corre **standalone** — no depende de `femiscraper/` ni de Postgres, porque en este punto del workflow esos módulos pueden no existir todavía. Su única tarea es capturar la realidad HTTP/HTML hoy y dejarla cristalizada en:
- snapshots usables como fixtures de los tests posteriores (REQ-TEST-01 en `specs/scraping.md`),
- un reporte legible por humanos,
- una tabla actualizada en `crashscraper-patterns.md`.

**Stakeholders:** alumno (para decidir el orden de implementación del §3 de la guía), co-directora (valida el criterio de sección policiales), futuros scrapers (consumen los fixtures).

## Goals / Non-Goals

**Goals:**
- Verificar HTTP 2xx en las 10 URLs listadas en `specs/scraping.md`.
- Capturar `tests/fixtures/html/<fuente>/listado.html` como snapshot reproducible.
- Detectar, para cada medio, si los selectores de listado documentados en `crashscraper-patterns.md` siguen matcheando algún elemento (heurística rápida, no parsing completo).
- Emitir un reporte `docs/validacion-fuentes-2026-04-19.md` con matriz de resultados y una recomendación (`usar patrón crashscraper` / `reimplementar desde cero` / `medio caído`).
- Código de salida `0` cuando todos responden 2xx; `1` si alguno falla. Esto permite encadenarlo eventualmente en CI.

**Non-Goals:**
- No implementar ningún scraper real (`BaseScraper`, `RawArticle`) — eso es F2/§3.
- No persistir nada en Postgres — el script no toca la DB.
- No hacer parsing profundo del artículo (fecha, contenido, JSON-LD) — solo listado + primer link.
- No paginar — un solo GET por URL de sección es suficiente para validar disponibilidad + selector.
- No integrar con Alembic ni `uv run python -m femiscraper`.
- No reescribir `crashscraper-patterns.md` — solo rellenar la tabla de validación al final.

## Decisions

### Script standalone en `scripts/`, no módulo en `femiscraper/`
El script vive en `scripts/validate_sources.py` y se corre con `uv run python scripts/validate_sources.py`. Razón: en el momento de ejecutar este change, `femiscraper/__init__.py` y `config.py` pueden no existir. Además, la validación de fuentes es una tarea one-off de investigación, no parte del runtime de producción — mantenerla fuera del package evita que futuras refactorizaciones del módulo principal rompan el script.

**Alternativas consideradas:**
- Módulo `femiscraper/tools/validate.py`: descartado porque acopla la validación al package principal y requiere que `add-core-infrastructure` ya esté aplicado.
- Jupyter notebook en `notebooks/`: descartado porque no es reproducible desde CLI y el entregable del TF pide scripts versionables.

### Hardcodear la lista de fuentes en el script
Las 10 fuentes se definen como una constante `SOURCES: list[Source]` en el propio script. Razón: en este punto del workflow no existe `config.py` ni la tabla de fuentes del ORM. Duplicar la lista es aceptable porque el script se corre una sola vez y cualquier cambio en las URLs se refleja en `specs/scraping.md` primero (fuente de verdad) y se copia al script.

**Alternativas consideradas:**
- Leer desde `specs/scraping.md`: descartado — parsear markdown es frágil.
- Leer desde un YAML compartido: descartado — over-engineering para un script one-off.

### Heurística de selectores: `soup.select(...)` contra patrón documentado
Para cada medio con referencia en `crashscraper-patterns.md`, el script intenta los selectores CSS documentados (ej. `soup.find_all('article')` para El Tribuno, `a[href*="/policiales/"]` para Somos Jujuy) y reporta cuántos elementos matchean. Si matchea >= 1 → `patrón_aplica: probable ✅`; si matchea 0 → `patrón_aplica: NO ⚠️`. No se parsea fecha ni título — eso queda para el scraper real.

Para los 4 medios sin referencia, el script solo guarda el snapshot y marca `patrón_aplica: N/A - reimplementar`.

### User-Agent de browser para todos
Se usa el mismo `DEFAULT_USER_AGENT` que `BaseScraper` (Chrome desktop). Razón: Jujuy al Día bloquea bots IA (documentado en spec). Usar UA browser en todos simplifica el código y evita falsos negativos por detección de bots en otros medios.

### Delay corto entre requests, sin retry
`time.sleep(1.5)` entre GETs. Sin retry en este script — si un medio falla, se reporta y listo (el script se puede volver a correr). Razón: este no es un scraper de producción; no queremos enmascarar problemas reales de disponibilidad con retries. Timeout de 15s por request (consistente con `BaseScraper.timeout`).

### Reporte como markdown con fecha en el nombre
`docs/validacion-fuentes-2026-04-19.md`. El nombre con fecha permite correr el change nuevamente en el futuro (ej. `validate-sources` al inicio de un semestre siguiente) sin sobrescribir el histórico. La fecha se toma de `date.today()` al correr el script, pero para este change la dejamos fija `2026-04-19` para reproducibilidad.

### Snapshots como fixtures reutilizables
Los HTMLs se guardan en `tests/fixtures/html/<fuente>/listado.html` — exactamente el path que `REQ-TEST-01` de `specs/scraping.md` manda usar. Así el trabajo de este change alimenta directamente los tests de cada `add-<fuente>-scraper` siguiente sin duplicar GETs.

## Risks / Trade-offs

- **[Riesgo] El IP del alumno queda registrado en logs de los medios** → Mitigación: delay de 1.5s entre requests, UA de browser estándar, 1 solo GET por medio (10 requests totales). No se usa proxy; no es ético camuflar la investigación académica.
- **[Riesgo] Un medio responde 2xx pero con página de captcha/bloqueo** → Mitigación: la heurística de selectores detecta esto — si matchea 0 elementos con el patrón documentado, se marca ⚠️ en el reporte incluso con HTTP 200. El alumno revisa el snapshot manualmente.
- **[Riesgo] Los snapshots se vuelven obsoletos en semanas** → Trade-off aceptado: son fixtures para tests determinísticos, no documentación viva. Cuando un scraper empiece a fallar en producción, se corre `validate-sources` de nuevo y se actualiza el fixture.
- **[Riesgo] Los 4 medios sin referencia (Portal del Norte, Jujuy Noticias, Qué Pasa Jujuy, Jujuy al Día) pueden requerir análisis HTML profundo que no cabe en este change** → Trade-off aceptado: el change solo garantiza el snapshot + disponibilidad. El análisis estructural vive en el `design.md` de cada `add-<fuente>-scraper` posterior, que leerá el fixture capturado aquí.
- **[Riesgo] Jujuy al Día bloquea aun con UA browser** → Mitigación: el reporte lo documenta explícitamente; se trata como decisión de alcance para el `add-jujuyaldia-scraper` (posiblemente requiera Selenium/Playwright, fuera del alcance de F2 si es necesario).
- **[Trade-off] Hardcodear las 10 URLs duplica con `specs/scraping.md`** → Aceptado porque el script es one-off y la divergencia se detecta trivialmente si alguien cambia la spec y no el script (el reporte no coincidirá con las fuentes listadas).
