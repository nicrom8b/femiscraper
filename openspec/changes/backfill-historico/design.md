## Context

Ver `proposal.md - Why`. Restricciones que moldean el diseño:

- `BaseScraper` recibe `fecha_limite` y cada scraper corta con
  `if fecha < self.fecha_limite: return` (p. ej. `eltribuno.py:98`,
  `somosjujuy.py:108`, `todojujuy.py:116`). Es un **piso**, no una ventana.
- El sondeo `docs/sondeo-historico-2020-2026-05-17.md` mapeó la profundidad de
  cada medio, pero es de mayo 2026 y derivó: `jujuyaldia` quedó detrás de
  Cloudflare y `portaldelnorte` pasó de 126 a 157 posts.
- La deduplicación por URL exacta ya existe (`repo.existe`), así que repetir
  corridas es seguro.
- Los delays (`DELAY_PAGINA=3s`) hacen que una corrida profunda sea larga; hay
  que poder cortar y reanudar.

## Goals / Non-Goals

**Goals:**
- Llevar el corpus a `2021-01-01` en las fuentes que expongan archivo.
- No alterar la semántica de la ingesta diaria.
- Idempotencia y reporte claro del alcance real por fuente.

**Non-Goals:**
- Wayback Machine para los medios sin archivo navegable.
- Cambios de schema o migraciones.
- Reentrenar el clasificador (solo se mide su comportamiento sobre datos viejos).

## Decisions

### Ventana por invocación, no `FECHA_LIMITE` global

Alternativas: (a) bajar el default en `config.py`; (b) variable de entorno por
corrida; (c) **flags `--desde/--hasta` que construyen los scrapers con esa
ventana**. Se elige (c): (a) haría que cada `ingest` diario re-pagine años; (b)
es frágil para cron y difícil de auditar. La ventana se traduce en
`fecha_desde`/`fecha_hasta` en `BaseScraper`, dejando `fecha_limite` intacto.

### Descubrimiento por sub-sitemap como modo de los scrapers

Alternativas: (a) subir `MAX_PAGINAS` del frontend; (b) clientes de sitemap
separados por fuente; (c) **un modo sitemap dentro de `somosjujuy`/`todojujuy`**.
Se elige (c) porque el frontend de esos medios no expone el archivo (el sitemap
sí: `somosjujuy` desde 2018-02, `todojujuy` desde 2012-01). El modo se activa
cuando hay ventana histórica o con flag explícito; el modo frontend sigue siendo
el default de la ingesta diaria.

- `somosjujuy`: leer `sitemap.xml` (índice) → filtrar `sitemapNoticias<YYYYMM>.xml`
  del rango → extraer `<loc>` que contengan `/policiales/` con sufijo `-n\d+`.
- `todojujuy`: leer `sitemap-index.xml` → `sitemap-YYYYMM.xml.gz` →
  `gzip.decompress` → filtrar por URL. **Confirmado en el spike:** cada `<loc>`
  codifica la sección (`/policiales/<slug>-nNNNN`), así que el filtro es por
  path `/policiales/`, sin fetch por artículo.

### `jujuyaldia` y Cloudflare: falso positivo

El spike descartó el bloqueo. `curl` recibe `403 / Just a moment`, pero el
scraper usa `requests`, cuyo fingerprint TLS pasa el WAF: WP REST API devuelve
`200` y `X-WP-Total=14085` (más viejo 2010-12-12). **No hace falta impersonación.**
La lección para el sondeo: validar con el mismo stack (`requests`) que usa el
scraper, no con `curl`.

### Alcance real por fuente (spike 2026-10-15)

| Fuente | Vía | Techo real | Volumen 2021+ (aprox.) |
|---|---|---|---|
| jujuyaldia | WP REST cat 6 | 2010-12 | ~4.900 |
| todojujuy | sitemap `.xml.gz` | 2012-01 | ~4.200 (~73/mes) |
| somosjujuy | sub-sitemap | 2018-02 | ~6.000 (~108/mes) |
| elsubmarino | WP REST tags | 2017-07 | ~700 (464 + 475 tags) |
| jujuynoticias | WP REST search | 2021-10 | ~140 |
| portaldelnorte | WP REST cat 28 | 2023-08 | ~100 (no llega a 2021) |
| pregon | AJAX | **~2025-06** | ver riesgo |

Estimado total nuevo: **~15.000 noticias** (vs. 5.310 actuales).

### Orquestación y reanudación

Se corre **por fuente** con `--desde 2021-01-01` (sin `--hasta`), apoyándose en
la dedup por URL para reanudar. El reporte de alcance se calcula con
`MIN/MAX(fecha)` de lo persistido en la corrida. No se introduce tabla de
checkpoint: es estado derivable de la propia DB.

### Downstream

Tras el backfill, las noticias entran sin clasificar. Se ejecuta
`classify → embed → extraer` con los comandos existentes (`ingest`), o los
pasos sueltos. Antes de confiar en el filtro binario sobre datos viejos se mide
precisión sobre una muestra etiquetada a mano.

## Risks / Trade-offs

- **[`pregon` no llega a 2021]** (confirmado en spike) → su AJAX se estanca en
  ~2025-06 repitiendo la misma ventana y luego rate-limita (respuesta no-JSON).
  Mitigación: agregar retry/backoff y revisar la semilla de `ContentsExist`; si
  no rinde, `pregon` queda con cobertura ~2025-06 y se documenta como limitación.
- **[Domain shift del clasificador]** → medir precisión sobre muestra 2021–2024
  antes de asumir que `relevante` es comparable.
- **[Volumen de embeddings / costo LLM]** → correr por fuente y acotar con
  `--limit` en `embed`/`extraer`.
- **[Corridas largas]** → backup previo de la DB (`backups/` ya se usa) y
  ejecución fuera del horario del scheduler para evitar solapamiento.

## Migration Plan

1. Backup de la DB. ✅ (2026-10-15)
2. Fase 1: quick wins con `scrape --desde 2021-01-01` (jujuynoticias,
   elsubmarino, jujuyaldia, portaldelnorte). `pregon` queda condicionado al fix
   de paginación/rate limit.
3. Fase 2: modo sitemap (somosjujuy, todojujuy) + tests.
4. Fase 3: documentar límites y actualizar `docs/sondeo-historico-*.md` y
   `ARCHITECTURE.md`.
5. Downstream: `classify → embed → extraer` por lotes.
6. Rollback: las noticias de backfill se identifican por `fecha_scraping`;
   `DELETE` por rango de fecha si hay que revertir.

## Open Questions

- ¿`pregon` puede avanzar más allá de ~2025-06 con retry/backoff y otra semilla
  de `ContentsExist`, o se documenta como cobertura parcial? (Fase 1, tarea 5.3.)
- ¿Aguanta el clasificador binario (calibrado 2025–2026) sobre datos 2021–2024,
  o hay que recalibrar? (Fase 6, tarea 6.1.)
