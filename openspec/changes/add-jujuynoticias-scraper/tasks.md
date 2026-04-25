## 1. Preparación y fixtures

- [ ] 1.1 Verificar paginación estática: hacer `GET https://jujuynoticias.com.ar/category/policiales/page/2/` con User-Agent browser y confirmar si devuelve artículos distintos a la página 1
  - Si devuelve artículos distintos → usar paginación `/page/N/` (D2, camino principal)
  - Si devuelve el mismo contenido o redirige → usar WP REST API `GET /wp-json/wp/v2/posts?categories=6&per_page=9&page=N` (D2, camino alternativo)
  - Anotar el resultado en un comentario en `jujuynoticias.py`

- [ ] 1.2 Capturar `tests/fixtures/html/jujuynoticias/articulo.html`: hacer GET a cualquier artículo del `listado.html` (ej. el de la fecha más reciente) y guardar el HTML completo

- [ ] 1.3 Inspeccionar `articulo.html`: verificar si hay `<script type="application/ld+json">` con `@type: "NewsArticle"` y campo `articleBody`; tomar nota para D3 (si existe, usar JSON-LD; si no, usar `div.vw-post-content > p`)

## 2. Implementación del scraper

- [ ] 2.1 Crear `femiscraper/scrapers/jujuynoticias.py` con la clase `JujuyNoticiasScraper(BaseScraper)`:

  ```python
  # Estructura mínima esperada
  import re
  from datetime import date
  from typing import Iterator
  from bs4 import BeautifulSoup
  from femiscraper.scrapers.base import BaseScraper, RawArticle

  BASE_URL = "https://www.jujuynoticias.com.ar/category/policiales"
  DATE_RE = re.compile(r"/(\d{4})/(\d{2})/(\d{2})/")

  class JujuyNoticiasScraper(BaseScraper):
      @property
      def fuente(self) -> str:
          return "jujuynoticias"

      def scrape(self, repo) -> Iterator[RawArticle]:
          ...  # ver tareas 2.2–2.5
  ```

- [ ] 2.2 Implementar `_paginar()` (método privado) que itera páginas:
  - Camino principal (si 1.1 confirmó que `/page/N/` funciona):
    - Página 1: `GET BASE_URL + "/"`; páginas siguientes: `GET BASE_URL + f"/page/{n}/"`
    - Fin: HTTP 404 o respuesta con 0 elementos `div.vw-post-box a.vw-post-box__link`
  - Camino alternativo (WP REST API):
    - `GET /wp-json/wp/v2/posts?categories=6&per_page=9&page={n}&_fields=link,date`
    - Fin: HTTP 400 (WordPress lo señaliza cuando `page > total_pages`)
  - En ambos casos: `time.sleep(self.delay_pagina)` entre páginas

- [ ] 2.3 Implementar extracción de links y fechas del listado:
  - Selector: `soup.select("div.vw-post-box a.vw-post-box__link")`
  - Fecha desde URL: `DATE_RE.search(link["href"])` → `date(int(m[1]), int(m[2]), int(m[3]))`
  - Fallback fecha (si URL no tiene fecha): `time_tag = link.find_parent().select_one("time[itemprop='datePublished']")` → `datetime.fromisoformat(time_tag["datetime"]).date()`
  - Verificar `fecha < self.fecha_limite` → si es True para todos los artículos de la página, retornar señal de stop

- [ ] 2.4 Implementar extracción de artículo individual `_extraer_articulo(url, fecha)`:
  - `repo.existe(url)` → si True, skip (no hacer GET)
  - `html = self._get(url)` → `soup = BeautifulSoup(html, "html.parser")`
  - Título: `soup.select_one("h1.vw-post-title") or soup.select_one("h1")` → `.get_text(strip=True)`
  - Si `articulo.html` tiene JSON-LD NewsArticle con `articleBody`:
    - Usar `articleBody` como `contenido`; `str(script_tag)` como parte de `contenido_crudo`
  - Si no:
    - `contenedor = soup.select_one("div.vw-post-content") or soup.select_one("article")`
    - `contenido_crudo = str(contenedor)`
    - `contenido = "\n\n".join(p.get_text(strip=True) for p in contenedor.select("p") if p.get_text(strip=True))`
  - Retornar `RawArticle(url=url, titulo=titulo, contenido=contenido, contenido_crudo=contenido_crudo, fecha=fecha, fuente=self.fuente)`

- [ ] 2.5 Ensamblar `scrape(self, repo)` como generator:
  - Para cada página de `_paginar()`:
    - Extraer lista de `(url, fecha)` de los artículos
    - Si todos tienen `fecha < self.fecha_limite` → `return` (stop)
    - Para cada `(url, fecha)` con `fecha >= self.fecha_limite`:
      - `yield self._extraer_articulo(url, fecha, repo)` — o skip si `repo.existe(url)` (ya manejado en 2.4)

## 3. Tests unitarios

- [ ] 3.1 Crear `tests/scrapers/test_jujuynoticias.py` con:

  **Test de parsing de listado (unitario):**
  ```python
  def test_parsear_listado_extrae_urls_y_fechas():
      html = Path("tests/fixtures/html/jujuynoticias/listado.html").read_text()
      soup = BeautifulSoup(html, "html.parser")
      links = soup.select("div.vw-post-box a.vw-post-box__link")
      assert len(links) >= 1
      for link in links:
          url = link["href"]
          m = DATE_RE.search(url)
          assert m is not None, f"URL sin fecha: {url}"
          fecha = date(int(m[1]), int(m[2]), int(m[3]))
          assert isinstance(fecha, date)
  ```

  **Test de parsing de artículo (unitario):**
  ```python
  def test_parsear_articulo_produce_raw_article():
      html = Path("tests/fixtures/html/jujuynoticias/articulo.html").read_text()
      scraper = JujuyNoticiasScraper(fecha_limite=date(2025, 1, 1))
      # Llamar al método privado de extracción directamente
      article = scraper._extraer_articulo_desde_html(
          url="https://www.jujuynoticias.com.ar/2025/04/10/slug-ejemplo/",
          fecha=date(2025, 4, 10),
          html=html,
      )
      assert article.url == "https://www.jujuynoticias.com.ar/2025/04/10/slug-ejemplo/"
      assert article.titulo  # no vacío
      assert article.contenido  # no vacío
      assert article.contenido_crudo  # no vacío
      assert article.fecha == date(2025, 4, 10)
      assert article.fuente == "jujuynoticias"
  ```

- [ ] 3.2 Refactorizar `_extraer_articulo()` para exponer un método testeable `_extraer_articulo_desde_html(url, fecha, html)` que recibe el HTML ya descargado — esto permite tests unitarios sin mock HTTP

## 4. Test de integración con DB real

- [ ] 4.1 Agregar al archivo de test el test de integración:

  ```python
  @pytest.mark.integration
  def test_scrape_guarda_articulos_y_deduplica(db_session):
      """Integración: JujuyNoticiasScraper con HTTP mockeado + DB real."""
      import responses as resp_mock

      listado_html = Path("tests/fixtures/html/jujuynoticias/listado.html").read_text()
      articulo_html = Path("tests/fixtures/html/jujuynoticias/articulo.html").read_text()

      # Extraer la primera URL válida del listado
      soup = BeautifulSoup(listado_html, "html.parser")
      primer_link = soup.select_one("div.vw-post-box a.vw-post-box__link")
      articulo_url = primer_link["href"]

      repo = NoticiaRepository(db_session)
      scraper = JujuyNoticiasScraper(fecha_limite=date(2025, 1, 1))

      with resp_mock.RequestsMock() as rsps:
          # Página 1 del listado
          rsps.add(resp_mock.GET, re.compile(r".*/category/policiales.*"), body=listado_html)
          # Página 2 devuelve vacío (fin de paginación)
          rsps.add(resp_mock.GET, re.compile(r".*/category/policiales/page/2/.*"), body="<html></html>")
          # Artículo
          rsps.add(resp_mock.GET, articulo_url, body=articulo_html)

          articulos = list(scraper.scrape(repo))

      assert len(articulos) >= 1
      result, noticia = repo.guardar(articulos[0])
      assert result == GuardarResult.GUARDADA
      assert noticia is not None
      assert noticia.fuente == "jujuynoticias"
      assert noticia.clasificacion == "sin_clasificar"
      assert noticia.embeddings_ok is False

      # Segunda pasada: deduplicación
      result2, _ = repo.guardar(articulos[0])
      assert result2 == GuardarResult.DUPLICADA
  ```

## 5. Verificación final

- [ ] 5.1 Correr `uv run pytest tests/scrapers/test_jujuynoticias.py -v` y confirmar que todos los tests pasan (incluyendo el de integración con Postgres real)
- [ ] 5.2 Correr `uv run ruff check femiscraper/scrapers/jujuynoticias.py tests/scrapers/test_jujuynoticias.py` y corregir errores
- [ ] 5.3 Verificar que `scrape()` es efectivamente un generator: `assert inspect.isgeneratorfunction(JujuyNoticiasScraper.scrape)`
- [ ] 5.4 Confirmar que `REQ-SCR-02` se cumple: en el test de integración, llamar a `scrape()` dos veces y verificar que la segunda vez no hace ningún GET al artículo (usando el contador de llamadas de `responses`)
