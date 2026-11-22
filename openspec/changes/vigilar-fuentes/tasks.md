## 1. Diagnóstico (2026-11-22)

- [x] 1.1 Volumen y última nota por medio en producción (solo lectura)
- [x] 1.2 `quepasajujuy`: 403 a User-Agent de Chrome (con y sin headers de navegador), 200 a uno honesto; mismo resultado desde la Mac y desde el servidor; `robots.txt` permite todo
- [x] 1.3 `pregon`: el scraper lee y parsea; el sitio entero no publica desde el 05/11
- [x] 1.4 `jujuynoticias`: sitio activo; la búsqueda "policial" no tiene resultados nuevos desde el 01/10
- [x] 1.6 Huecos normales por medio (2026-09-07 → 2026-11-21): grandes 1–2 días; `portaldelnorte` 22 (p90 13), `elsubmarino` 10 (p90 6), `jujuynoticias` 15 (p90 14): un umbral fijo no sirve
- [x] 1.5 Causa de fondo: `ScraperRunner` traga la excepción y la etapa `scrape` reporta `ok`

## 2. Tests primero

- [x] 2.1 `quepasajujuy` usa el User-Agent propio; otro scraper conserva el default
- [x] 2.2 `ScraperRunner`: un scraper que falla queda con `error` y los demás terminan
- [x] 2.3 `IngestPipeline`/`format_resumen`: avisos debajo de su etapa, `TOTAL: ok con avisos (N)`, `ok` y código de salida sin cambios
- [x] 2.4 `vigilancia`: umbral por medio (mínimo, 2 × p90, pocos huecos), aviso por hueco, medio sin notas, medio al día sin aviso, medio chico con huecos largos sin aviso; avisos de scrapers con error
- [x] 2.5 `dias_con_notas_por_fuente`

## 3. Implementación

- [x] 3.1 `USER_AGENT_FEMISCRAPER` en `base.py` y uso en `quepasajujuy.py`
- [x] 3.2 `ScrapeStats.error` y registro en `runner.py`
- [x] 3.3 `StageResult.avisos`, `IngestStats.avisos`, `format_resumen`
- [x] 3.4 `ALERTA_FUENTE_DIAS` en `config.py`; `femiscraper/vigilancia.py`; `dias_con_notas_por_fuente` en el repositorio; avisos en `_ingest_stage_scrape`
- [x] 3.5 Suite completa (611), `ruff`; prueba real: el scraper de `quepasajujuy` lee las notas del 21 y 22/11 con el User-Agent propio (sin guardar); simulación de los avisos con los datos de producción del 22/11: avisa `quepasajujuy` (error), `pregon` (16 días, umbral 8) y `jujuynoticias` (37 días, umbral 4), y ningún medio activo

## 3 bis. Segunda causa en `quepasajujuy` (encontrada al desplegar)

- [x] 3b.1 La corrida manual del 2026-11-22 11:06 recuperó solo 21 notas (del 19 al 22/11): el sitio ignora `?page=N` desde el mismo rediseño y devuelve siempre la primera página. Paginación nueva: el POST del botón "Ver más" (`data-url` → `/0/seccion/list/ajax.vnc`), verificada contra el sitio hasta el 07/11
- [x] 3b.2 Modo backfill (`scrape --desde`): no corta en páginas ya guardadas, para recuperar el hueco del 12 al 18/11
- [x] 3b.3 Tests (paginación por "Ver más", botón siguiente en la respuesta, backfill) y suite completa: 614
- [x] 3b.4 El primer backfill informó 42 guardadas y no persistió ninguna: el servidor cortó la conexión en un POST de "Ver más" (`RemoteDisconnected`), que no tenía reintentos, y el runner hizo rollback de todo el recorrido. Arreglo: `BaseScraper._post` con los mismos reintentos que `_get`, y el runner confirma lo ya guardado cuando falla el scraper (no cuando falla la base). Tests de ambos; suite completa: 616

## 4. Docs

- [x] 4.1 `ARCHITECTURE.md` (medios, resumen de la ingesta, incidente), `CLAUDE.md` (tabla de scrapers)

## 5. Despliegue (OK de Jorge el 2026-11-22)

- [x] 5.1 Desplegado el 2026-11-22: `5aeefea` (11:05), `91d01cd` y `54e1c3c` (paginación "Ver más", reintentos y commit parcial). Rebuild de `ingest-job` y `femiscraper-mcp`, MCP recreado con `--no-deps`, `chatbot-api-1` reiniciado; Postgres sin reiniciar
- [x] 5.2 Recuperación: ingesta manual (21 notas del 19 al 22/11) y backfill `scrape --fuente quepasajujuy --desde 2026-11-12` (64 notas). `quepasajujuy` queda con notas todos los días del 12 al 22/11 (5 a 16 por día); total 903. Ingesta posterior: 11 relevantes nuevas, clasificadas, indexadas y pasadas por la capa 2 (v7): 4 `no_aplica`, 0 abstenciones. El resumen muestra `TOTAL: ok con avisos (2)` (`pregon` 16 días, `jujuynoticias` 37 días)

## 6. Decisión sobre `pregon` (2026-11-22)

- [x] 6.1 Pregón dejó de cargar notas en la web el 05/11 y publica la edición impresa como flipbook en `pregon.com.ar/edicionimpresa/` (12 páginas escaneadas por día, sin texto; el visor exige sesión de suscriptor). Opciones evaluadas: pedir acceso al diario, dejarla inactiva, o usar una suscripción con OCR. Decisión de Jorge: **dejarla como fuente inactiva** y documentarla como limitación del corpus. El scraper queda; el aviso de la ingesta la sigue mostrando por si el diario vuelve a publicar en la web
