## 1. Fixture de artículo

- [ ] 1.1 Verificar que `tests/fixtures/html/somosjujuy/listado.html` existe (capturado en `validate-sources`) y contiene al menos un link con el patrón `-n\d+$`
- [ ] 1.2 Hacer GET manual a un artículo real de Somos Jujuy (por ejemplo el primer link extraído del `listado.html`) y guardar el HTML en `tests/fixtures/html/somosjujuy/articulo.html`
  ```bash
  python -c "
  import requests
  r = requests.get('https://www.somosjujuy.com.ar/policiales/<slug>-nNNNN',
                   headers={'User-Agent': 'Mozilla/5.0 ...'})
  open('tests/fixtures/html/somosjujuy/articulo.html','w').write(r.text)
  "
  ```
- [ ] 1.3 Verificar que `articulo.html` contiene un bloque `<script type="application/ld+json">` con `@type: NewsArticle`, `datePublished` y `headline`
- [ ] 1.4 Verificar que `articulo.html` contiene `<article class="content">` con párrafos `<p>`

## 2. Implementar `femiscraper/scrapers/somosjujuy.py`

- [ ] 2.1 Crear el archivo con imports: `json`, `re`, `BeautifulSoup`, `date`, `Iterator`, `BaseScraper`, `RawArticle`
- [ ] 2.2 Definir constante `POLICIALES_URL = "https://www.somosjujuy.com.ar/policiales/"`
- [ ] 2.3 Implementar `SomosJujuyScraper(BaseScraper)` con `fuente = "somosjujuy"`
- [ ] 2.4 Implementar `_extraer_links(self, html: str) -> list[str]`:
  - `soup.select('a[href*="/policiales/"]')`
  - Filtrar por `re.search(r'-n\d+$', href)`
  - Retornar lista de hrefs deduplicados (preservar orden con `dict.fromkeys`)
- [ ] 2.5 Implementar `_parse_articulo(self, html: str, url: str) -> RawArticle | None`:
  - Loop sobre `soup.find_all("script", type="application/ld+json")`
  - Parsear JSON, buscar `@type == "NewsArticle"`, extraer `datePublished` y `headline`
  - Si JSON-LD da `datePublished`, `fecha = date.fromisoformat(raw[:10])`
  - Si no hay `headline`, fallback: `soup.find("h1", class_="tit-ficha")`
  - Si no hay fecha: `return None` (artículo inválido)
  - Extraer contenido: `content_div = soup.find("article", class_="content")`; `paragraphs = content_div.find_all("p")`; `contenido = "\n\n".join(p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True))`
  - `contenido_crudo = str(content_div)`
  - Retornar `RawArticle(url=url, titulo=titulo, contenido=contenido, contenido_crudo=contenido_crudo, fecha=fecha, fuente=self.fuente)`
- [ ] 2.6 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]` (generator):
  ```
  pagina = 1
  last_html = ""
  while True:
      url_listado = POLICIALES_URL if pagina == 1 else f"{POLICIALES_URL}?page={pagina}"
      html = self._get(url_listado)
      if html == last_html:
          break   # fin de paginación
      last_html = html
      links = self._extraer_links(html)
      stop = False
      for href in links:
          if repo and repo.existe(href):
              continue
          art_html = self._get(href)
          articulo = self._parse_articulo(art_html, href)
          if articulo is None:
              continue
          if articulo.fecha < self.fecha_limite:
              stop = True
              break
          yield articulo
      if stop:
          break
      pagina += 1
      time.sleep(self.delay_pagina)
  ```
- [ ] 2.7 Verificar que `scrape()` nunca acumula en lista — solo `yield`
- [ ] 2.8 Correr `uv run ruff check femiscraper/scrapers/somosjujuy.py` y corregir errores

## 3. Tests unitarios — `tests/scrapers/test_somosjujuy.py`

- [ ] 3.1 Crear el archivo con imports: `pytest`, `responses`, `date`, `Path`, `SomosJujuyScraper`
- [ ] 3.2 Definir fixture `listado_html` que lee `tests/fixtures/html/somosjujuy/listado.html`
- [ ] 3.3 Definir fixture `articulo_html` que lee `tests/fixtures/html/somosjujuy/articulo.html`
- [ ] 3.4 Escribir `test_extraer_links(listado_html)`:
  - Instanciar `SomosJujuyScraper(fecha_limite=date(2025,1,1))`
  - Llamar `scraper._extraer_links(listado_html)`
  - Afirmar que el resultado es una lista no vacía
  - Afirmar que todos los hrefs contienen `/policiales/` y terminan con `-n` seguido de dígitos
  - Afirmar que no hay duplicados
- [ ] 3.5 Escribir `test_parse_articulo(articulo_html)`:
  - Instanciar scraper
  - Llamar `scraper._parse_articulo(articulo_html, "https://www.somosjujuy.com.ar/policiales/test-n123")`
  - Afirmar que el resultado es un `RawArticle` no nulo
  - Afirmar `articulo.url`, `articulo.titulo`, `articulo.contenido`, `articulo.fecha` no vacíos/nulos
  - Afirmar `articulo.fuente == "somosjujuy"`
  - Afirmar `isinstance(articulo.fecha, date)`
- [ ] 3.6 Escribir `test_paginacion_fin_por_contenido_duplicado()` (unitario con `responses`):
  - Registrar GET a página 1 con `listado_html` (sin artículos válidos para simplificar — solo probar que la paginación para)
  - Registrar GET a página 2 con el mismo `listado_html` (simula contenido duplicado)
  - Instanciar scraper con `delay_pagina=0, delay_articulo=0`
  - `list(scraper.scrape())` — afirmar que no falla y termina (no loop infinito)

## 4. Test de integración — DB real

- [ ] 4.1 Agregar `test_integracion_guardar_y_deduplicar(db_session, articulo_html)` en `tests/scrapers/test_somosjujuy.py`:
  - Usar `@responses.activate`
  - Registrar listado página 1 (con un link de artículo real)
  - Registrar listado página 2 (contenido duplicado del 1 → fin)
  - Registrar el artículo con `articulo_html`
  - Instanciar `NoticiaRepository(db_session)` y `SomosJujuyScraper(fecha_limite=date(2025,1,1), delay_articulo=0, delay_pagina=0)`
  - `articulos = list(scraper.scrape(repo=repo))`
  - Afirmar `len(articulos) >= 1`
  - `result, noticia = repo.guardar(articulos[0])`; afirmar `result == GuardarResult.GUARDADA`
  - `result2, _ = repo.guardar(articulos[0])`; afirmar `result2 == GuardarResult.DUPLICADA`
- [ ] 4.2 Verificar que el test de integración limpia su estado vía rollback (ya garantizado por el fixture `db_session` de `conftest.py`)

## 5. Ejecución y verificación

- [ ] 5.1 Levantar Postgres: `docker compose up -d postgres`
- [ ] 5.2 Correr solo los tests de somosjujuy: `uv run pytest tests/scrapers/test_somosjujuy.py -v`
- [ ] 5.3 Confirmar que los 4 tests pasan (2 unitarios + 1 paginación + 1 integración)
- [ ] 5.4 Correr suite completa para confirmar no regresiones: `uv run pytest -v`
- [ ] 5.5 Correr `uv run ruff check femiscraper/ tests/` y confirmar 0 errores

## 6. Validación final

- [ ] 6.1 Verificar que `SomosJujuyScraper` puede instanciarse e invocarse manualmente (dry run sin DB):
  ```bash
  uv run python -c "
  from datetime import date
  from femiscraper.scrapers.somosjujuy import SomosJujuyScraper
  s = SomosJujuyScraper(fecha_limite=date(2025,1,1))
  print(s.fuente)  # debe imprimir: somosjujuy
  "
  ```
- [ ] 6.2 Verificar que el scraper está exportado o accesible desde `femiscraper/scrapers/__init__.py` (agregar import si el runner lo requiere)
- [ ] 6.3 Commitear: `femiscraper/scrapers/somosjujuy.py`, `tests/scrapers/test_somosjujuy.py`, `tests/fixtures/html/somosjujuy/articulo.html`
