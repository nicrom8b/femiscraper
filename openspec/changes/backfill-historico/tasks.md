## 1. Preparación y spikes de viabilidad

- [x] 1.1 Hacer backup de la DB en `backups/` y verificar que el dump se puede listar (`pg_restore -l`) antes de tocar datos
- [x] 1.2 Spike `jujuyaldia` + Cloudflare: **resuelto** — `curl` recibe 403 pero `requests` (el stack del scraper) recibe 200 (`X-WP-Total=14085`). No hace falta impersonación; backfill completo viable (~4.896 policiales desde 2021)
- [x] 1.3 Spike `todojujuy` sitemap: **resuelto** — el `.xml.gz` descomprime OK y cada URL codifica la sección (`/policiales/…-nNNNN`), ~73 policiales/mes. Se filtra por URL, sin fetch por artículo
- [x] 1.4 Confirmar profundidad real: jujuyaldia 2010 (4.896 desde 2021), todojujuy 2012 (~73/mes), somosjujuy 2018 (~108/mes), elsubmarino 2017 (tags), jujuynoticias 2021-10 (141), portaldelnorte 2023-08 (157); ⚠️ pregon se estanca en ~2025-06 y rate-limita → no alcanza 2021 con el método actual. Registrado en `design.md`

## 2. Ventana histórica en scrapers

- [x] 2.1 Test en `tests/scrapers/test_base.py`: `BaseScraper` acepta `fecha_desde`/`fecha_hasta` opcionales y `fecha_limite` sigue funcionando sin ellas
- [x] 2.2 Implementar `fecha_desde`/`fecha_hasta` en `BaseScraper` (`scrapers/base.py`) y verificar el test anterior en verde
- [x] 2.3 adaptar los scrapers para usar `piso` (ventana o límite) en su condición de corte; test por scraper y de runner que comprueban que una fecha fuera de rango no se persiste
- [x] 2.4 Verificar el comportamiento por defecto: suite de scrapers en verde (67 passed, 10 deselected) sin ventana

## 3. CLI: flags `--desde` / `--hasta`

- [x] 3.1 Test en `tests/test_cli_scrape.py`: `scrape --desde 2021-01-01` construye los scrapers con esa ventana sin alterar `settings.FECHA_LIMITE`
- [x] 3.2 Agregar `--desde`/`--hasta` a `cmd_scrape` en `main.py` y pasarlos a `_build_scrapers`; verificar el test en verde
- [x] 3.3 Verificar que `scrape` sin flags sigue usando `FECHA_LIMITE` (test de regresión)

## 4. Modo sitemap

- [x] 4.1 Test `somosjujuy`: a partir de un índice de sitemap fixture, el modo histórico selecciona los meses del rango y extrae solo URLs `/policiales/`
- [x] 4.2 Implementar el modo sitemap de `somosjujuy` (`sitemap.xml` → sub-sitemaps mensuales) y verificar el test en verde
- [x] 4.3 Test `todojujuy`: el modo histórico descomprime un `.xml.gz` fixture y extrae los artículos del rango
- [x] 4.4 Implementar el modo sitemap de `todojujuy` con `gzip` y el filtro de policiales definido en 1.3; verificar el test en verde
- [x] 4.5 Test: un mes sin sub-sitemap no corta la corrida (continúa con los meses restantes)
- [x] 4.6 Validar que el modo frontend (ingesta diaria) sigue siendo el default sin ventana

## 5. Corridas de backfill reales

- [x] 5.1 Correr `scrape --fuente jujuynoticias --desde 2021-01-01`: **121 guardadas** nuevas (20 → 141), rango 2021-10-29 → 2026-10-01, 0 inválidas
- [x] 5.2 Correr `scrape --fuente elsubmarino --desde 2021-01-01`: **374 guardadas** (161 → 535), rango 2021-01-03 → 2026-10-12
- [x] 5.3 Correr `scrape --fuente pregon --desde 2021-01-01`: **639 guardadas** (373 → 1.012), techo real **2025-06-01** (el AJAX se estanca y luego da HTTP 400). Fix aplicado: no corta por "página conocida" y el AJAX falla graceful
- [x] 5.4 Correr `scrape --fuente portaldelnorte --desde 2021-01-01`: **32 guardadas** (126 → 158), techo real 2023-08-23 confirmado
- [x] 5.5 Correr `scrape --fuente jujuyaldia --desde 2021-01-01`: **4.024 guardadas** (879 → 4.903), rango 2021-01-01 → 2026-10-15 (API WP trae contenido embebido)
- [x] 5.6 Correr `scrape --fuente somosjujuy --desde 2021-01-01` en modo sitemap: **6.535 guardadas** (834 → 7.492), desde 2021-01
- [x] 5.7 Correr `scrape --fuente todojujuy --desde 2021-01-01` en modo sitemap: **2.198 guardadas** (1.123 → 3.321), desde 2021-01
- [x] 5.8 Verificar idempotencia: repetir una de las corridas y confirmar `guardadas == 0`

## 6. Downstream y validación

- [ ] 6.1 Medir la precisión del clasificador binario sobre una muestra etiquetada a mano de 2021–2024 y registrar el resultado; decidir si se necesita recalibrar — **muestra lista**: `dataset_labels_binario_2021_2024.csv` (140 filas: 25 relevantes + 10 irrelevantes por año, muestreo reproducible por `md5`), falta la etiqueta manual en la columna `etiqueta_manual`
- [x] 6.2 Correr `classify` sobre las noticias nuevas y verificar que todas quedan con `clasificacion` no nula — 0 `sin_clasificar` (2026-10-21)
- [x] 6.3 Correr `embed` por lotes y verificar que no quedan `relevante` sin embedding — 2.417/2.417 con embedding
- [x] 6.4 Correr `extraer` sobre los nuevos `relevante` y registrar cobertura/abstenciones — 0 pendientes; 55 abstenciones (`requiere_revision`, sin `tipo_caso`); corregido el tope de tokens (`LLM_MAX_TOKENS=8192`) que truncaba el JSON en noticias ambiguas
- [x] 6.5 Reportar el corpus final: total, rango por fuente, `femicidios_confirmados()` antes/después — 19.651 noticias (5.247 pre-backfill + 14.404); `femicidios_confirmados()` 344 → 1.086 notas con `tipo_caso` femicidio/tentativa
- [x] 6.6 Verificar `uv run alembic check` en sync (no se esperan cambios de schema) — sin operaciones pendientes

## 7. Documentación y cierre

- [x] 7.1 Actualizar `docs/sondeo-historico-*.md` con el resultado real de cada fuente (alcanzado vs techo)
- [x] 7.2 Actualizar `ARCHITECTURE.md` y `README.md` con la cobertura temporal resultante
- [x] 7.3 Registrar los límites de `eltribuno`, `jujuyalmomento` y `quepasajujuy` como limitación de fuente
- [x] 7.4 Correr suite completa + `ruff check` + `alembic check` en verde — 429 passed (`-m "not slow"`) contra un Postgres descartable, porque el `.env` apunta a la base de producción; `ruff` y `alembic check` limpios
- [x] 7.5 `docker compose build` y validación de `scrape` con `--desde` en la imagen `batch` — imágenes `app`, `ingest-job` y `femiscraper-mcp` construidas; `scrape --help` muestra `--desde`/`--hasta`
