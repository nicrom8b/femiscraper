## Why

`femiscraper/scrapers/jujuynoticias.py` no existe. Jujuy Noticias (`jujuynoticias.com.ar`) es uno de los 10 medios de la fase F2 y está marcado como "reimplementar desde cero" en `scraping.md` — no tiene referencia en CrashScraper. El HTML del sitio fue capturado en `tests/fixtures/html/jujuynoticias/listado.html` durante el change `validate-sources`. La inspección del fixture confirma que los artículos se renderizan vía elementos `a.vw-post-box__link` con fecha directamente codificada en la URL (`/YYYY/MM/DD/slug/`) — lo que simplifica la extracción de fecha sin parseo de HTML adicional. Sin este scraper el corpus de policiales de Jujuy queda incompleto.

## What Changes

- **`femiscraper/scrapers/jujuynoticias.py`** — clase `JujuyNoticiasScraper(BaseScraper)` que:
  - Pagina la sección `https://jujuynoticias.com.ar/category/policiales/` usando paginación WordPress estándar `/page/N/` (fallback si la paginación es AJAX: reintentar con WP REST API `?page=N` o detectar página vacía como señal de fin)
  - Extrae links con `soup.select("div.vw-post-box a.vw-post-box__link")`
  - Extrae la fecha directamente de la URL del artículo con regex `r"/(\d{4})/(\d{2})/(\d{2})/"` — sin necesidad de parsear HTML del artículo para obtener la fecha
  - Verifica `repo.existe(url)` antes de hacer GET al artículo completo (REQ-SCR-02)
  - Detiene la paginación cuando todos los artículos de una página tienen `fecha < FECHA_LIMITE` (REQ-SCR-01)
  - Extrae título vía `soup.find("h1").get_text(strip=True)` con fallback a `soup.find("title").get_text()`
  - Extrae contenido de `article > p` o `div.vw-post-content p`
  - Implementa `scrape()` como generator puro (yield), nunca acumula lista

- **`tests/fixtures/html/jujuynoticias/articulo.html`** — fixture de un artículo individual (a capturar antes de implementar)

- **`tests/scrapers/test_jujuynoticias.py`** — tres tests obligatorios según REQ-TEST-01:
  1. Test unitario: parsing de `listado.html` → URLs extraídas y fechas derivadas de URL correctas
  2. Test unitario: parsing de `articulo.html` → `RawArticle` con todos los campos no nulos
  3. Test de integración: `JujuyNoticiasScraper.scrape()` con HTTP mockeado (`responses`) + DB real → verifica `GuardarResult.GUARDADA` y deduplicación

## Capabilities

### New Capabilities
- `scraping:jujuynoticias` — extracción de noticias policiales de `jujuynoticias.com.ar`: selector `a.vw-post-box__link`, fecha extraída de URL, paginación WordPress `/page/N/`, deduplicación por URL exacta, stop en `FECHA_LIMITE`.

### Modified Capabilities
<!-- Ninguna: BaseScraper, NoticiaRepository y el pipeline no cambian -->

## Impact

- **Código nuevo:** `femiscraper/scrapers/jujuynoticias.py` (1 clase, ~90 líneas), `tests/scrapers/test_jujuynoticias.py` (~110 líneas)
- **Fixtures:** `tests/fixtures/html/jujuynoticias/articulo.html` (nuevo); `listado.html` ya existe desde `validate-sources`
- **Dependencias:** todas ya instaladas (`requests`, `beautifulsoup4`, `python-dateutil`)
- **Sin impacto en:** `BaseScraper`, `NoticiaRepository`, Alembic, modelo `Noticia`, Docker
- **Requiere:** Postgres corriendo (`docker compose up -d postgres`) para el test de integración
- **Riesgo paginación:** si la paginación es estrictamente AJAX (isotope/packery JS visible en el fixture), el endpoint `/page/N/` puede devolver la misma página 1 siempre; en ese caso explorar WP REST API (`/wp-json/wp/v2/posts?categories=6&per_page=9&page=N`) como alternativa — documentar resultado en el design
