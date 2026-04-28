## 1. Fixture HTML para artículo

- [ ] 1.1 Verificar que `tests/fixtures/html/eltribuno/listado.html` existe (snapshot de validate-sources) y tiene artículos en la estructura `<article>` o `class_='article-item'`
- [ ] 1.2 Crear `tests/fixtures/html/eltribuno/articulo.html` — hacer GET manual a un artículo real de eltribuno.com con URL en formato `YYYY-M-D-HH-MM-SS-slug` y guardar el HTML
  - La URL del artículo debe tener fecha >= 2025-01-01 para que el fixture sea útil en tests
  - Ejemplo URL esperada: `https://www.eltribuno.com/jujuy/policiales/2025-3-15-0-0-0-titulo-noticia`

## 2. Implementar `ElTribunoScraper`

- [ ] 2.1 Crear `femiscraper/scrapers/eltribuno.py` con la clase `ElTribunoScraper(BaseScraper)`:
  - Constante `BASE_URL = "https://www.eltribuno.com/jujuy/policiales"`
  - Property `fuente` retorna `"eltribuno"`
  - Método privado `_extraer_fecha_url(url: str) -> date | None` que parsea `YYYY-M-D` del slug final de la URL (split por `/` y luego split por `-`, tomar partes [0], [1], [2])
  - Método privado `_links_listado(soup: BeautifulSoup) -> list[str]` que extrae hrefs: probar `soup.find_all('article')` primero, luego `soup.find_all(class_='article-item')`; para cada item buscar `item.find('a')['href']`; normalizar URLs relativas con urljoin
  - Método privado `_titulo_listado(item) -> str` que prueba `item.find('h2')`, luego `item.find('h3')`, luego `item.find(class_='title')`
  - Método privado `_parsear_articulo(url: str, html: str, fecha: date) -> RawArticle` que extrae `article.find_all('p')` y construye el `RawArticle`

- [ ] 2.2 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]`:
  - Loop de paginación empezando en `pagina = 1`
  - URL: `BASE_URL` si página 1, `f"{BASE_URL}/{pagina}"` para el resto
  - `time.sleep(self.delay_pagina)` entre páginas (no antes de la primera)
  - Para cada URL en `_links_listado(soup)`:
    1. Extraer fecha con `_extraer_fecha_url(url)`
    2. Si `fecha is None`: saltar artículo (log warning)
    3. Si `fecha < self.fecha_limite`: `return` (detiene paginación)
    4. Si `repo is not None and repo.existe(url)`: `continue` (REQ-SCR-02)
    5. Hacer `self._get(url)` para obtener HTML del artículo
    6. `yield self._parsear_articulo(url, html, fecha)`
  - Si la página no tiene artículos: `break`

- [ ] 2.3 Agregar `ElTribunoScraper` al `__init__.py` de scrapers si corresponde

## 3. Tests unitarios

- [ ] 3.1 Crear `tests/scrapers/test_eltribuno.py`

- [ ] 3.2 Test `test_extraer_fecha_url_valida`:
  - Input: `"https://www.eltribuno.com/jujuy/2025-3-15-0-0-0-titulo-noticia"`
  - Assert: retorna `date(2025, 3, 15)`

- [ ] 3.3 Test `test_extraer_fecha_url_invalida`:
  - Input: URL sin el patrón de fecha (ej. `"/jujuy/policiales"`)
  - Assert: retorna `None`

- [ ] 3.4 Test `test_links_listado_con_fixture`:
  - Cargar `tests/fixtures/html/eltribuno/listado.html`
  - Llamar `scraper._links_listado(soup)`
  - Assert: retorna una lista no vacía de URLs que contienen `eltribuno.com`

- [ ] 3.5 Test `test_parsear_articulo_con_fixture`:
  - Cargar `tests/fixtures/html/eltribuno/articulo.html`
  - Llamar `scraper._parsear_articulo(url, html, date(2025, 3, 15))`
  - Assert: `raw.url` no vacío, `raw.titulo` no vacío, `raw.contenido` no vacío, `raw.contenido_crudo` contiene HTML, `raw.fecha == date(2025, 3, 15)`, `raw.fuente == "eltribuno"`

- [ ] 3.6 Test `test_scrape_detiene_en_fecha_limite`:
  - Mockear `scraper._get` con `responses` o `unittest.mock.patch` para retornar:
    - En la primera llamada (listado): HTML con 2 artículos, uno con fecha 2025-03-15 y otro con fecha 2024-12-10
    - En la segunda llamada (artículo): HTML del artículo válido
  - Scraper instanciado con `fecha_limite=date(2025, 1, 1)`
  - Assert: `list(scraper.scrape())` retorna exactamente 1 artículo (el de 2025-03-15), no el de 2024-12-10

- [ ] 3.7 Test `test_scrape_salta_url_existente`:
  - Crear `MockRepo` con `existe(url)` que retorna `True`
  - Mockear `scraper._get` para el listado; artículos con fecha >= 2025-01-01
  - Assert: `list(scraper.scrape(repo=mock_repo))` retorna 0 artículos (todos ya existen)
  - Assert: `_get` fue llamado solo una vez (para el listado, no para los artículos)

## 4. Test de integración con DB real

- [ ] 4.1 En `tests/scrapers/test_eltribuno.py`, agregar test `test_integracion_guardar_articulo`:
  - Usar fixture `db_session` de `conftest.py` (Postgres real)
  - Crear `NoticiaRepository(session=db_session)`
  - Crear un `RawArticle` de eltribuno válido (url única, titulo, contenido, fecha >= 2025-01-01)
  - Llamar `repo.guardar(raw)`
  - Assert: resultado es `(GuardarResult.GUARDADA, noticia)` con `noticia.fuente == "eltribuno"` y `noticia.clasificacion == "sin_clasificar"`
  - Assert segunda llamada con misma URL: `(GuardarResult.DUPLICADA, None)`

## 5. Lint y verificación final

- [ ] 5.1 Correr `uv run ruff check femiscraper/scrapers/eltribuno.py tests/scrapers/test_eltribuno.py` y corregir todos los errores
- [ ] 5.2 Correr `uv run pytest tests/scrapers/test_eltribuno.py -v` y confirmar que todos los tests pasan
- [ ] 5.3 Verificar manualmente que `scraper.fuente == "eltribuno"` y que el scraper es instanciable con solo `fecha_limite=date(2025, 1, 1)`
