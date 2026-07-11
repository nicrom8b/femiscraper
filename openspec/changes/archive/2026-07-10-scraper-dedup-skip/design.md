## Context

`ScraperRunner` corre cada scraper en su propio thread con su propia sesión SQLAlchemy (ver `openspec/specs/scraper-runner/spec.md`, requirement "Cada scraper usa sesión de BD independiente"). Hoy el dedup ocurre únicamente **después** de descargar el artículo completo, vía `repo.guardar()` devolviendo `GuardarResult.DUPLICADA`. Esa spec no menciona ningún mecanismo de skip previo al fetch — es correcta y sigue vigente para el caso general.

Aparte, y de forma no documentada, 7 de los 10 scrapers ya implementan un parámetro `repo` opcional en `scrape()` (y `todojujuy` lo implementa en `__init__`) para saltear la descarga del detalle si la URL ya existe en la base. Ese código nunca se ejecuta hoy porque `ScraperRunner._scrape_into` llama `scraper.scrape()` sin argumentos. El resultado: cada corrida incremental de `scrape`/`ingest` vuelve a descargar el historial completo de cada fuente hasta `FECHA_LIMITE`, no solo lo nuevo.

La legacy spec `openspec/specs/scraping.md` (REQ-SCR-02) sí exige explícitamente el chequeo previo al GET — mostrando que la intención original del proyecto era este comportamiento, solo que quedó sin terminar de conectar.

## Goals / Non-Goals

**Goals:**
- Que un `repo.existe(url)` verdadero evite el GET del detalle del artículo (no solo el `guardar()` posterior).
- Uniformar el mecanismo: todos los scrapers reciben `repo` en `scrape(repo=...)`, ninguno en `__init__`.
- Mantener el dedup por `guardar()` como red de seguridad (sigue existiendo, sin cambios).

**Non-Goals:**
- No cambiar la arquitectura de threads/sesiones de `ScraperRunner` (cada thread sigue con su propia sesión/repo).
- No cambiar el criterio de deduplicación (sigue siendo por URL exacta).

## Decisions

### 1. `repo` viaja en `scrape()`, no en `__init__`

`ScraperRunner` construye todos los scrapers en `_build_scrapers()` antes de que exista ninguna sesión (cada sesión se abre recién dentro del thread de cada scraper, en `_run_scraper`). Pasar `repo` por constructor —como hace hoy `todojujuy`— es estructuralmente incompatible con eso. La única forma consistente es que `repo` viaje como argumento de `scrape()`, que se invoca ya dentro del thread con la sesión abierta. Se migra `todojujuy` a este patrón, alineándolo con los otros 7.

### 2. `somosjujuy` y `quepasajujuy` reciben el mismo parámetro

Por consistencia — las 10 fuentes deben comportarse igual ante re-scrapes incrementales. Se agrega `repo: NoticiaRepository | None = None` a ambas `scrape()` con el mismo `if repo is not None and repo.existe(url): continue` que ya usan las otras 7.

### 3. `ScraperRunner._scrape_into` pasa `repo=repo` siempre

Como las 10 fuentes van a aceptar el parámetro tras este change, no hace falta ninguna detección de firma (`inspect.signature`) ni try/except — se llama uniformemente `scraper.scrape(repo=repo)`.

### 4bis. Parar paginación cuando una página entera ya es conocida (descubierto durante smoke test)

En `todojujuy`, `pregon`, `jujuyalmomento`, `somosjujuy` y `quepasajujuy`, la fecha de un artículo solo se conoce **después** de descargar su detalle (`_parsear_articulo`/`_parse_articulo`). Con el skip activado, un artículo ya conocido nunca se descarga → nunca se chequea su fecha → el corte por `fecha < fecha_limite` no se dispara si **todos** los artículos de una página ya existen. Sin un corte adicional, estas 5 fuentes paginarían hasta agotar el sitio completo (o `MAX_PAGINAS`), en vez de detenerse al alcanzar contenido ya scrapeado — confirmado en smoke test real contra `todojujuy` (13+ min sin terminar).

Las otras 5 fuentes (`eltribuno`, `elsubmarino`, `portaldelnorte`, `jujuynoticias`, `jujuyaldia`) obtienen la fecha directamente del listado (URL, HTML de listado, o respuesta de API) **antes** de decidir el skip, así que no tienen este problema.

**Fix:** en las 5 fuentes afectadas, si `repo` fue provisto y **todas** las URLs de la página/lote actual ya existían (ninguna requirió GET de detalle), se corta la paginación ahí — asumiendo que el listado es cronológico descendente y que una página 100% conocida implica que lo que sigue también lo es. Con `repo=None` el comportamiento no cambia (nunca se activa este corte).

### 4. El dedup por `guardar()` no se toca

Sigue siendo la fuente de verdad para las stats (`guardadas`/`duplicadas`/`invalidas`) — el skip previo es puramente una optimización de red/tiempo, no cambia qué se persiste ni las métricas reportadas.

## Risks / Trade-offs

- **[Riesgo]** Si una fuente actualiza un artículo ya existente (mismo URL, contenido nuevo) después de guardado, el skip por `repo.existe()` evita releerlo → no se detectarían ediciones posteriores.
  **Mitigación:** este es el comportamiento que la spec legacy (REQ-SCR-02) ya pedía explícitamente, y el dedup por URL exacta del proyecto nunca contempló actualizar contenido de artículos ya guardados (ver `CLAUDE.md`: "Deduplicación por URL exacta — conservar múltiples artículos del mismo hecho"). No es una regresión de comportamiento esperado.
- **[Riesgo]** Migrar `todojujuy` de `__init__(repo=...)` a `scrape(repo=...)` rompe la construcción de 2 tests existentes.
  **Mitigación:** se actualizan en este mismo change (`tests/scrapers/test_todojujuy.py`).
- **[Trade-off]** No se optimiza la paginación (seguir bajando página por página hasta `fecha_limite` aunque todos los artículos de esa página ya existan) — se acepta como no-goal explícito para no cambiar el criterio de corte de paginación sin discusión aparte.

## Migration Plan

Sin pasos de despliegue especiales — es un cambio de código de aplicación sin migraciones de schema. Se valida corriendo `scrape --fuente todojujuy` dos veces seguidas y confirmando que la segunda corrida es sensiblemente más rápida (solo pagina hasta encontrar la primera URL ya conocida... nota: no se corta ahí por el Non-Goal de paginación, pero cada artículo ya conocido se saltea sin GET de detalle).
