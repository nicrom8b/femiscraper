# Change: Backfill histórico — scraping hacia atrás hasta 2021

## Why

El corpus cubre **2025-01 → hoy** en 5 fuentes y **2026 → hoy** en las otras 5
(5.310 noticias). Para un observatorio de femicidios una serie que arranca en
2025 no permite análisis de tendencia ni comparación pre/post política pública.
El sondeo de mayo (`docs/sondeo-historico-2020-2026-05-17.md`) probó que al
menos 7 de 10 medios exponen archivo hasta 2021 o antes, pero el backfill nunca
se ejecutó: `FECHA_LIMITE=2025-01-01` (`femiscraper/config.py:8`) acota toda
corrida.

## What Changes

- **Meta `2021-01-01`.** Correr los scrapers hacia atrás hasta 2021, best-effort
  por fuente.
- **Ventana de fechas sin tocar el piso global.** Nuevos flags
  `scrape --desde YYYY-MM-DD --hasta YYYY-MM-DD` que overridean `FECHA_LIMITE`
  solo para esa corrida. La ingesta diaria sigue cortando en `2025-01-01`.
- **Modo de descubrimiento por sub-sitemap** para `somosjujuy`
  (`sitemapNoticias<YYYYMM>.xml`, desde 2018-02) y `todojujuy`
  (`sitemap-YYYYMM.xml.gz`, desde 2012-01), que es la única vía a su archivo.
- **Desbloquear `jujuyaldia`**: su WP REST API hoy responde `403 / Just a moment`
  (WAF de Cloudflare) desde el host de scraping; sin eso su backfill no avanza.
- **Reporte de alcance por fuente.** El resumen informa el rango
  `[más viejo, más nuevo]` efectivamente cubierto, para distinguir "llegué a
  2021" de "el medio no archiva más atrás".
- **Límites documentados:** `eltribuno`, `jujuyalmomento` y `quepasajujuy` solo
  exponen cobertura reciente por restricción del medio; se registra como
  limitación conocida, no como fallo del scraper.
- **Downstream:** las notas recuperadas entran sin clasificar y pasan por
  `classify → embed → extraer` como cualquier nota nueva.

## Capabilities

### New Capabilities

- `historical-backfill`: corrida de scraping sobre una ventana histórica,
  mejor-esfuerzo por fuente, idempotente y reanudable, con reporte del rango
  temporal alcanzado por cada medio.

### Modified Capabilities

- `scraping`: los scrapers aceptan una ventana `[desde, hasta]` además del piso,
  y `somosjujuy`/`todojujuy` agregan descubrimiento por sub-sitemap mensual.
- `cli`: subcomando `scrape` con `--desde`/`--hasta`.

## Impact

- **Código:** `femiscraper/scrapers/base.py` (`BaseScraper`), cada scraper,
  `somosjujuy.py`, `todojujuy.py`, `jujuyaldia.py`, `femiscraper/main.py`
  (`cmd_scrape`), `femiscraper/config.py`.
- **Datos:** hasta ~15–20k noticias nuevas sin clasificar (5.310 actuales);
  ~2,5–3,5k quedarán `relevante` y consumirán embeddings + capa 2 LLM.
- **Infra:** corridas largas (delays de 3 s/página); conviene backup previo de
  la DB y correr por fuente.
- **Sin cambios de schema:** no hay migración Alembic.
- **Docs:** actualizar `docs/sondeo-historico-*.md` con el resultado real y
  `ARCHITECTURE.md` con la cobertura alcanzada.
