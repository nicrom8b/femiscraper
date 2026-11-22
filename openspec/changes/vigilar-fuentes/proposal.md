## Why

Tres medios dejaron de ingresar notas y la ingesta siguió informando `TOTAL: ok` (verificado el 2026-11-22):

| Medio | Última nota | Causa raíz |
|---|---|---|
| `quepasajujuy` (~9,8 notas/día, 3.º en volumen) | 12/11 | El sitio responde 403 a todo User-Agent que diga Chrome (incluso con los headers de un Chrome real) y 200 a uno que se identifica honestamente; su `robots.txt` permite todo |
| `pregon` | 06/11 | El sitio no publica nada desde el 05/11 en ninguna sección; el scraper funciona |
| `jujuynoticias` | 15/10 | El sitio está activo, pero la búsqueda "policial" de su API solo devuelve partes institucionales (último del 01/10); la categoría `policiales` tiene 0 notas. Fuente marginal (5 relevantes en el corpus) |

El problema de fondo es otro: `ScraperRunner` atrapa la excepción de cada scraper, la manda al log y devuelve conteos en cero, y la etapa `scrape` de la ingesta suma esos ceros y reporta `ok`. Es el patrón de los postmortems del repo: la falla se reporta como éxito o como silencio. `quepasajujuy` estuvo 10 días caído sin que nadie se enterara.

## What Changes

- **`quepasajujuy`** se identifica como `femiscraper/1.0 (investigación académica UNJu)`. Los otros nueve scrapers mantienen su User-Agent.
- **`quepasajujuy`** pagina con el botón "Ver más" del sitio (POST a `/0/seccion/list/ajax.vnc` con los datos del `data-url` del botón): desde el mismo rediseño el sitio ignora `?page=N`. Con `--desde` (backfill) no corta en páginas ya guardadas.
- **`ScrapeStats.error`**: el runner registra el error de cada scraper que falla, en lugar de devolver ceros indistinguibles de "no hubo notas".
- **Avisos en la ingesta**: la etapa `scrape` informa, por medio, (a) los scrapers que fallaron, con el error, y (b) los medios cuyo hueco sin notas nuevas supera su umbral: el doble del p90 de sus huecos de los últimos 90 días, con un mínimo de `ALERTA_FUENTE_DIAS` (4). Un umbral fijo daría falsos avisos en los medios chicos, que normalmente pasan hasta 10–22 días sin notas. El resumen marca `TOTAL: ok con avisos (N)` y lista cada aviso. La ingesta sigue corriendo y el código de salida no cambia (decisión de Jorge: se informa en el resumen, sin alerta externa).

## Fuera de alcance

- Arreglar `pregon` (el medio no publica) y cambiar la estrategia de `jujuynoticias` (fuente marginal): quedan visibles en los avisos.
- Alerta externa (webhook o mail).

## Capabilities

### Modified Capabilities

- `scraper-runner`: `ScrapeStats` con `error`; un scraper fallido queda identificado.
- `ingest`: avisos por medio en el resumen.
- `scraping`: User-Agent propio de `quepasajujuy`.

## Impact

- **Código:** `scrapers/quepasajujuy.py`, `scrapers/runner.py`, `ingest.py`, `main.py` (etapa `scrape`), `storage/repository.py` (días con notas por fuente), `vigilancia.py` (umbrales), `config.py` (`ALERTA_FUENTE_DIAS`).
- **Sin migraciones.**
- **Deploy:** rebuild de `ingest-job` (y del MCP por consistencia de imagen). La próxima ingesta recupera las notas de `quepasajujuy` desde el 12/11 que sigan en su listado.
