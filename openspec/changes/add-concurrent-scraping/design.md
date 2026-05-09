## Context

`ScraperRunner` (introducido en `add-scraper-runner`) itera los scrapers secuencialmente. Cada scraper tiene delays internos de 2–3s por artículo para no sobrecargar los servidores de noticias. Con 10 scrapers corriendo uno tras otro, la duración total es la suma de todos los tiempos individuales. Los scrapers no comparten estado: cada uno tiene su propio `requests.Session` y opera sobre su propia fuente independiente.

## Goals / Non-Goals

**Goals:**
- Ejecutar los scrapers en paralelo mediante `ThreadPoolExecutor`
- Parámetro `max_workers` configurable en `ScraperRunner` (default: `len(scrapers)`)
- Mantener la interfaz pública de `ScraperRunner.run()` sin cambios: misma firma, mismo tipo de retorno (`list[ScrapeStats]`)
- Manejo de errores por future: un scraper que falla no cancela los demás

**Non-Goals:**
- Scraping asincrónico con `asyncio` (requeriría reescribir los scrapers con `aiohttp`)
- Paralelismo a nivel de artículos dentro de un mismo scraper
- Rate limiting global entre scrapers (cada uno ya maneja sus propios delays)
- Cambios en los scrapers individuales

## Decisions

**D1: `ThreadPoolExecutor` sobre `ProcessPoolExecutor`**

Los scrapers son I/O-bound (HTTP requests + delays). Threads son suficientes y más livianos que procesos. `ProcessPoolExecutor` agregaría overhead de serialización sin beneficio real para I/O-bound work.

**D2: `ThreadPoolExecutor` sobre `asyncio`**

`asyncio` requeriría reescribir todos los scrapers con `aiohttp` (cambio invasivo). `ThreadPoolExecutor` es un cambio interno al runner únicamente — los scrapers síncronos existentes funcionan sin modificación.

**D3: `max_workers=len(scrapers)` como default**

Permite que todos los scrapers arranquen simultáneamente. Como cada uno tiene sus propios delays de cortesía, no hay riesgo de saturar un único servidor: cada scraper apunta a un dominio distinto. El usuario puede reducirlo si lo desea.

**D4: Recolección de resultados via `as_completed()`**

Permite loguear el progreso a medida que terminan los scrapers (en vez de esperar a que terminen todos). Los `ScrapeStats` se acumulan en orden de finalización y se retornan al final.

**D5: Thread-safety de `NoticiaRepository`**

`requests.Session` es per-scraper (thread-safe). El punto de contención es la sesión SQLAlchemy compartida entre threads. Mitigación: cada scraper recibe su propia sesión DB independiente, creada al inicio de su future.

## Risks / Trade-offs

- [Riesgo: contención en la BD con múltiples sesiones simultáneas] → Mitigación: PostgreSQL maneja concurrencia; la deduplicación ya usa `IntegrityError` como fallback seguro.
- [Riesgo: logs entrelazados difíciles de leer] → Mitigación: cada log incluye `fuente` como prefijo; aceptable para F2.
- [Trade-off: `max_workers` demasiado alto puede sobrecargar la red local] → El default de `len(scrapers)` = 10 es razonable; documentar opción de reducirlo.
