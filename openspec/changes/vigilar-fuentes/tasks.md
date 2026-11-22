## 1. Diagnóstico (2026-11-22)

- [x] 1.1 Volumen y última nota por medio en producción (solo lectura)
- [x] 1.2 `quepasajujuy`: 403 a User-Agent de Chrome (con y sin headers de navegador), 200 a uno honesto; mismo resultado desde la Mac y desde el servidor; `robots.txt` permite todo
- [x] 1.3 `pregon`: el scraper lee y parsea; el sitio entero no publica desde el 05/11
- [x] 1.4 `jujuynoticias`: sitio activo; la búsqueda "policial" no tiene resultados nuevos desde el 01/10
- [x] 1.6 Huecos normales por medio (2026-09-07 → 2026-11-21): grandes 1–2 días; `portaldelnorte` 22 (p90 13), `elsubmarino` 10 (p90 6), `jujuynoticias` 15 (p90 14): un umbral fijo no sirve
- [x] 1.5 Causa de fondo: `ScraperRunner` traga la excepción y la etapa `scrape` reporta `ok`

## 2. Tests primero

- [ ] 2.1 `quepasajujuy` usa el User-Agent propio; otro scraper conserva el default
- [ ] 2.2 `ScraperRunner`: un scraper que falla queda con `error` y los demás terminan
- [ ] 2.3 `IngestPipeline`/`format_resumen`: avisos debajo de su etapa, `TOTAL: ok con avisos (N)`, `ok` y código de salida sin cambios
- [ ] 2.4 `vigilancia`: umbral por medio (mínimo, 2 × p90, pocos huecos), aviso por hueco, medio sin notas, medio al día sin aviso, medio chico con huecos largos sin aviso; avisos de scrapers con error
- [ ] 2.5 `dias_con_notas_por_fuente`

## 3. Implementación

- [ ] 3.1 `USER_AGENT_FEMISCRAPER` en `base.py` y uso en `quepasajujuy.py`
- [ ] 3.2 `ScrapeStats.error` y registro en `runner.py`
- [ ] 3.3 `StageResult.avisos`, `IngestStats.avisos`, `format_resumen`
- [ ] 3.4 `ALERTA_FUENTE_DIAS` en `config.py`; `femiscraper/vigilancia.py`; `dias_con_notas_por_fuente` en el repositorio; avisos en `_ingest_stage_scrape`
- [ ] 3.5 Suite completa, `ruff`, build; prueba real del scraper de `quepasajujuy` contra el sitio (sin guardar)

## 4. Docs

- [ ] 4.1 `ARCHITECTURE.md` (medios, resumen de la ingesta, incidente), `CLAUDE.md` (tabla de scrapers)

## 5. Despliegue (requiere OK de Jorge)

- [ ] 5.1 Rebuild de `ingest-job` y `femiscraper-mcp`; recrear el MCP y reiniciar el chatbot
- [ ] 5.2 Corrida manual de la ingesta (`docker compose run --rm --no-deps ingest-job`): `quepasajujuy` guarda notas y el resumen muestra los avisos de `pregon` y `jujuynoticias`
