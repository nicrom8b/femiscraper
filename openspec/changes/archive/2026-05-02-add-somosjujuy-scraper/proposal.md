## Why

`femiscraper/scrapers/somosjujuy.py` no existe. La infraestructura central (`BaseScraper`, `NoticiaRepository`, Alembic) está implementada desde el change `add-core-infrastructure`, pero ningún scraper concreto ha sido escrito todavía. Somos Jujuy es el primer medio con referencia HTML completa en `crashscraper-patterns.md` — sus patrones de paginación (`?page=N`), extracción de links (`re.search(r'-n\d+$', href)`) y parsing de artículos (JSON-LD + fallback HTML) ya están documentados y validados. Implementarlo primero sirve como piloto del proceso para los demás scrapers de la fase F2.

## What Changes

- **`femiscraper/scrapers/somosjujuy.py`** — clase `SomosJujuyScraper(BaseScraper)` que:
  - Pagina `https://www.somosjujuy.com.ar/policiales/?page=N` detectando fin por contenido duplicado de página
  - Filtra links con `re.search(r'-n\d+$', href)` sobre `soup.select('a[href*="/policiales/"]')`
  - Extrae fecha y título vía JSON-LD (`datePublished`, `headline`); fallback título: `h1.tit-ficha`
  - Extrae contenido de `article.content > p`
  - Implementa `scrape()` como generator (yield), nunca como lista
  - Detiene paginación cuando fecha del artículo < `FECHA_LIMITE`
  - Verifica `repo.existe(url)` antes de hacer GET al artículo (REQ-SCR-02)

- **`tests/fixtures/html/somosjujuy/`** — ampliar con `articulo.html` (fixture del artículo individual); `listado.html` ya existe del change `validate-sources`

- **`tests/scrapers/test_somosjujuy.py`** — tres tests obligatorios según REQ-TEST-01:
  1. Test unitario: parsing de `listado.html` → lista de URLs encontradas
  2. Test unitario: parsing de `articulo.html` → `RawArticle` con todos los campos no nulos
  3. Test de integración: `SomosJujuyScraper.scrape()` con HTTP mockeado + DB real → verifica `GuardarResult.GUARDADA` y deduplicación

## Capabilities

### New Capabilities
- `scraping:somosjujuy` — extracción de noticias policiales de `somosjujuy.com.ar`: paginación `?page=N`, extracción vía JSON-LD con fallback HTML, deduplicación por URL exacta, stop en `FECHA_LIMITE`.

### Modified Capabilities
<!-- Ninguna: BaseScraper, NoticiaRepository y el pipeline no cambian -->

## Impact

- **Código nuevo:** `femiscraper/scrapers/somosjujuy.py` (1 clase, ~80 líneas), `tests/scrapers/test_somosjujuy.py` (~100 líneas)
- **Fixtures:** `tests/fixtures/html/somosjujuy/articulo.html` (nuevo); `listado.html` ya existe
- **Dependencias:** todas ya instaladas (`requests`, `beautifulsoup4`, `python-dateutil`, `dateparser`)
- **Sin impacto en:** `BaseScraper`, `NoticiaRepository`, Alembic, modelo `Noticia`, Docker
- **Requiere:** Postgres corriendo (`docker compose up -d postgres`) para el test de integración
- **Patrón piloto:** este change establece la estructura de archivos y tests que todos los `add-<fuente>-scraper` siguientes deben replicar
