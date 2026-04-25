## 1. Fixture de artículo individual

- [ ] 1.1 Obtener HTML de un artículo real de Qué Pasa Jujuy (sección policiales) y guardarlo en `tests/fixtures/html/quepasajujuy/articulo.html` — usar `curl` o el navegador con "Guardar como HTML completo"
- [ ] 1.2 Inspeccionar el HTML del artículo para confirmar: selector de contenido (`div.entry-content`, `div.post-body` u otro), presencia y formato de `<time datetime="...">`, URL canónica (verificar si hay `<link rel="canonical">` o `<meta property="og:url">`)
- [ ] 1.3 Confirmar el mecanismo de paginación del listado: abrir `https://www.quepasajujuy.com.ar/category/policiales?page=2` en el navegador y verificar si devuelve artículos distintos a la primera página (o probar `/page/2/`)

## 2. Implementar el scraper

- [ ] 2.1 Crear `femiscraper/scrapers/quepasajujuy.py` con la clase `QuePasaJujuyScraper(BaseScraper)`:
  - `fuente` property retorna `"quepasajujuy"`
  - `BASE_URL = "https://www.quepasajujuy.com.ar"`
  - `LISTADO_URL = "https://www.quepasajujuy.com.ar/category/policiales"`
- [ ] 2.2 Implementar método `_parse_listado(html: str) -> list[tuple[str, str]]` que:
  - Parsea el HTML con `BeautifulSoup(html, "html.parser")`
  - Selecciona todos los `article.item.news.withlink`
  - Para cada artículo extrae: `href` del primer `<a>` con atributo `href` (URL relativa) y texto del título (`h2` o `h3`)
  - Resuelve URL relativa a absoluta con `urljoin(BASE_URL, href)`
  - Retorna lista de `(url_absoluta, titulo)`
- [ ] 2.3 Implementar método `_parse_articulo(html: str, url: str) -> RawArticle | None` que:
  - Parsea el HTML con BeautifulSoup
  - Extrae fecha: primero `<time datetime="...">` (parsear con `date.fromisoformat()`), fallback `<meta property="article:published_time">`, fallback `dateparser.parse(text, languages=["es"])`
  - Retorna `None` si la fecha no puede parsearse (el caller lo contará como inválido)
  - Extrae contenido del bloque de texto principal (selector confirmado en tarea 1.2)
  - Extrae título del `<h1>` del artículo (más fiable que el título del listado)
  - Retorna `RawArticle(url=url, titulo=titulo, contenido=contenido_texto, contenido_crudo=html, fecha=fecha, fuente="quepasajujuy")`
- [ ] 2.4 Implementar `scrape(self) -> Iterator[RawArticle]` (generator) siguiendo REQ-SCR-01 a REQ-SCR-06:
  ```
  page = 1
  while True:
      url_pagina = f"{LISTADO_URL}?page={page}"
      html_listado = self._get(url_pagina)  # _get ya aplica delay + retry
      items = self._parse_listado(html_listado)
      if not items:
          break  # sin artículos → fin de paginación
      stop = False
      for (url_art, _titulo) in items:
          if repo.existe(url_art):  # REQ-SCR-02
              continue
          html_art = self._get(url_art)
          raw = self._parse_articulo(html_art, url_art)
          if raw is None:
              continue
          if raw.fecha < self.fecha_limite:  # REQ-SCR-01
              stop = True
              break
          yield raw
      if stop:
          break
      time.sleep(self.delay_pagina + random.uniform(0, 0.5))
      page += 1
  ```
  **Nota:** `scrape()` necesita acceso al `repo` para REQ-SCR-02. Recibir el `repo` como parámetro de `scrape(repo)` o como atributo del constructor (decisión: parámetro de `scrape(repo: NoticiaRepository)`).

## 3. Tests unitarios

- [ ] 3.1 Crear `tests/scrapers/test_quepasajujuy.py`
- [ ] 3.2 Test unitario `test_parse_listado_fixture`:
  - Leer `tests/fixtures/html/quepasajujuy/listado.html` desde disco
  - Instanciar `QuePasaJujuyScraper(fecha_limite=date(2025, 1, 1))`
  - Llamar `scraper._parse_listado(html)`
  - Asegurar que retorna exactamente 5 items (o el número real en el fixture)
  - Para cada item: `url` comienza con `"https://www.quepasajujuy.com.ar/"` y no está vacío el título
- [ ] 3.3 Test unitario `test_parse_articulo_fixture`:
  - Leer `tests/fixtures/html/quepasajujuy/articulo.html` desde disco
  - Llamar `scraper._parse_articulo(html, url="https://www.quepasajujuy.com.ar/policiales/test-slug/")`
  - Asegurar que el `RawArticle` retornado tiene: `url` no vacío, `titulo` no vacío, `contenido` no vacío, `fecha` de tipo `date`, `fuente == "quepasajujuy"`
  - Asegurar `raw.fecha >= date(2025, 1, 1)` (el artículo del fixture es reciente)
  - Verificar que `contenido_crudo` contiene el HTML original (no vacío)
- [ ] 3.4 Test unitario `test_scrape_detiene_en_fecha_limite` (con mock HTTP):
  - Usar `responses` (o `unittest.mock.patch`) para simular dos páginas: la primera con artículos recientes y una URL extra con fecha anterior al límite
  - Verificar que el generator detiene la iteración al encontrar el artículo fuera de límite
  - Verificar que los artículos fuera de límite NO son yieldeados

## 4. Test de integración con DB real

- [ ] 4.1 En `tests/scrapers/test_quepasajujuy.py`, agregar `test_scrape_guarda_en_db`:
  - Usar fixtures `db_session` y `make_raw_article` de `conftest.py`
  - Crear un `NoticiaRepository(db_session)`
  - Usar `responses` para mockear los GETs HTTP devolviendo el contenido de los fixtures locales
  - Llamar `list(scraper.scrape(repo=repo))` o iterar el generator y llamar `repo.guardar(raw)` para cada artículo
  - Verificar que al menos 1 `Noticia` fue guardada con `clasificacion="sin_clasificar"` y `fuente="quepasajujuy"`
  - Verificar que una segunda ejecución con el mismo mock devuelve 0 artículos nuevos (deduplicación por URL — REQ-SCR-02 + REQ-STR-01)

## 5. Lint y verificación final

- [ ] 5.1 Correr `uv run ruff check femiscraper/scrapers/quepasajujuy.py tests/scrapers/test_quepasajujuy.py` y corregir errores
- [ ] 5.2 Correr `uv run pytest tests/scrapers/test_quepasajujuy.py -v` y confirmar que todos los tests pasan
- [ ] 5.3 Verificar que el scraper está importable desde `femiscraper/scrapers/__init__.py` (o que el runner puede importarlo sin errores)
