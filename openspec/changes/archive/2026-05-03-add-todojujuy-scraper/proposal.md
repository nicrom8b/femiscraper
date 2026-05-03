## Why

Todo Jujuy (`https://www.todojujuy.com/policiales`) es una de las 6 fuentes con referencia
documentada en `crashscraper-patterns.md` y está validada como activa (HTTP 200, 43 links
de artículos detectados, change `validate-sources` 2026-04-19). Sin este scraper el corpus
carece de la cobertura de ese medio, que cubre policiales de Jujuy con periodicidad diaria.

La infraestructura central (`BaseScraper`, `NoticiaRepository`, Alembic) ya existe desde
el change `add-core-infrastructure`. Este change implementa únicamente el scraper
`femiscraper/scrapers/todojujuy.py` y sus tests, siguiendo los patrones conocidos de
`crashscraper-patterns.md` y los requisitos de `scraping.md`.

## What Changes

- **`femiscraper/scrapers/todojujuy.py`** — `TodoJujuyScraper(BaseScraper)` con:
  - `fuente = "todojujuy"`
  - Paginación numérica en ruta: página 0 sin sufijo, página N = `/N` (N ≥ 1)
  - Extracción de links: `soup.find_all('a', href=re.compile(r'n\d+$'))`
  - Fecha en artículo: `span.news-headline__date` con regex español
    (`'(\d+)\s+de\s+(\w+)\s+de\s+(\d{4})'`)
  - Título: `h1.news-headline__title`
  - Contenido: `div.col-12.col-lg-8 > p` filtrando párrafos con `"Copyright"` o
    `"Sumate al Canal"`
  - Verificación `repo.existe(url)` antes de cada GET al artículo (REQ-SCR-02)
  - Stop de paginación cuando la fecha del artículo es `< FECHA_LIMITE`

- **`tests/fixtures/html/todojujuy/articulo.html`** — snapshot HTML de un artículo
  representativo (complementa el `listado.html` ya capturado por `validate-sources`)

- **`tests/scrapers/__init__.py`** — init del subpaquete de tests de scrapers
- **`tests/scrapers/test_todojujuy.py`** — tests del scraper:
  - `test_parsear_links_listado` — unitario sobre `listado.html`
  - `test_parsear_articulo` — unitario sobre `articulo.html`
  - `test_integracion_guardar_articulo` — integración con DB real

## Capabilities

### New Capabilities

_(ninguna: la capacidad `scraping` ya está especificada en `openspec/specs/scraping.md`;
este change la implementa para la fuente `todojujuy`)_

### Modified Capabilities

_(ninguna: los requisitos EARS no cambian)_

## Impact

- **Depende de:** `add-core-infrastructure` aplicado (BaseScraper, NoticiaRepository,
  DB Postgres corriendo)
- **Fixture existente:** `tests/fixtures/html/todojujuy/listado.html` ya está capturado
  — solo falta `articulo.html`
- **Sin impacto en:** otros scrapers, Alembic, modelos ORM, config
- **Dependencias nuevas:** ninguna — `dateparser` (o regex manual) ya previsto en
  `pyproject.toml`
