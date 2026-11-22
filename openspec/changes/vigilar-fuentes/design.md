## Context

Ver `proposal.md` (diagnóstico del 2026-11-22). `ScraperRunner._run_scraper` envuelve cada scraper en `try/except Exception` y loguea; `_ingest_stage_scrape` (en `main.py`) devuelve solo sumas de `guardadas`, `duplicadas` e `invalidas`. `IngestPipeline` marca una etapa como fallida solo si lanza una excepción.

## Decisions

### 1. User-Agent honesto solo en `quepasajujuy`

`QuePasaJujuyScraper.__init__` pasa `user_agent=USER_AGENT_FEMISCRAPER` a `BaseScraper` (si quien lo construye no pidió otro). La constante vive en `base.py` para que otro scraper pueda usarla si un medio adopta la misma regla. No se cambia el default de los demás: hoy funcionan con el de Chrome.

### 2. Un error de scraper no hace fallar la etapa

Si la etapa `scrape` lanzara una excepción cuando falla un medio, `IngestPipeline` cortaría `classify`, `embed` y `extraer` por un solo sitio caído. En cambio, la etapa devuelve sus conteos más una lista de avisos y el resumen los muestra. El código de salida no cambia.

### 3. Avisos como parte del resultado de la etapa

`StageResult.avisos: list[str]` (default vacío). Una etapa puede devolver la clave `avisos` (lista de textos) en su dict; `IngestPipeline` la separa de los conteos. `IngestStats.avisos` junta los de todas las etapas. `format_resumen` imprime cada aviso debajo de su etapa (`    AVISO ...`) y la línea final pasa a `TOTAL: ok con avisos (N)`. `IngestStats.ok` no cambia: los avisos no son fallas.

### 4. Medios sin notas nuevas: umbral por medio

Un umbral fijo no sirve: medido sobre 2026-09-07 → 2026-11-21, los medios grandes guardan notas todos los días (hueco máximo 1–2 días) y los chicos tienen huecos normales largos (`portaldelnorte` hasta 22 días, p90 13; `elsubmarino` 10, p90 6; `jujuynoticias` 15, p90 14). Con 4 días fijos, los chicos avisarían todo el tiempo.

Umbral de cada medio = `max(ALERTA_FUENTE_DIAS, 2 × p90)` de sus huecos entre días con notas guardadas de los últimos 90 días (`ALERTA_FUENTE_DIAS = 4`). Se avisa si el hueco actual (hoy − último día con nota guardada) supera ese umbral, o si el medio no tiene ninguna nota. Con menos de 5 huecos en la ventana se usa el mínimo. El p90, a diferencia del máximo, casi no sube después de una caída larga.

Con los datos del 2026-11-22: `quepasajujuy` umbral 4 (habría avisado el 16/11), `pregon` 8 (lleva 16: avisa), `jujuynoticias` 28 (lleva 38: avisa), `portaldelnorte` 26, `elsubmarino` 12.

`NoticiaRepository.dias_con_notas_por_fuente(desde) -> dict[str, list[date]]` trae los días distintos con notas guardadas; el cálculo es una función pura en `femiscraper/vigilancia.py`, testeable sin base.

Texto de los avisos:
- `quepasajujuy: el scraper falló (RuntimeError: GET falló tras 3 reintentos: …)`
- `pregon: sin notas nuevas desde 2026-11-06 (16 días; umbral 8)`

## Risks / Trade-offs

- **Avisos permanentes de `pregon` y `jujuynoticias`** mientras sigan sin publicar: es información correcta. Si molestan, se agrega una lista de medios inactivos en un cambio posterior.
- **El sitio de `quepasajujuy` puede cambiar la regla de nuevo** → el aviso de error lo va a hacer visible en la próxima corrida.
