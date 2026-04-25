## 1. Fixture HTML del artículo

- [ ] 1.1 Verificar que `tests/fixtures/html/todojujuy/listado.html` existe (capturado por `validate-sources`). Si falta, capturarlo con `uv run python scripts/validate_sources.py` o con `curl -A "<UA>" https://www.todojujuy.com/policiales -o tests/fixtures/html/todojujuy/listado.html`
- [ ] 1.2 Inspeccionar `listado.html` y confirmar que `soup.find_all('a', href=re.compile(r'n\d+$'))` retorna al menos 1 elemento con href válido
- [ ] 1.3 Crear `tests/fixtures/html/todojujuy/articulo.html` con HTML mínimo representativo que incluya:
  - `<span class="news-headline__date">15 de marzo de 2025 - 10:30</span>`
  - `<h1 class="news-headline__title">Título de prueba del artículo</h1>`
  - `<div class="col-12 col-lg-8"><p>Párrafo de contenido uno.</p><p>Párrafo de contenido dos.</p><p>Copyright © Todo Jujuy</p><p>Sumate al Canal de WhatsApp</p></div>`
  - Usar datos ficticios — no incluir nombres reales ni datos identificatorios de víctimas

## 2. Scraper `femiscraper/scrapers/todojujuy.py`

- [ ] 2.1 Crear el archivo `femiscraper/scrapers/todojujuy.py` con imports:
  ```python
  import re
  from datetime import date
  from typing import Iterator
  from bs4 import BeautifulSoup
  from femiscraper.scrapers.base import BaseScraper, RawArticle
  from femiscraper.storage.repository import NoticiaRepository
  ```

- [ ] 2.2 Definir constantes del módulo:
  ```python
  BASE_URL = "https://www.todojujuy.com"
  SECCION_URL = f"{BASE_URL}/policiales"
  MAX_PAGINAS = 200
  FUENTE = "todojujuy"
  MESES = {
      "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
      "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
      "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
  }
  ```

- [ ] 2.3 Implementar `class TodoJujuyScraper(BaseScraper)` con:
  - Constructor: `__init__(self, repo: NoticiaRepository, fecha_limite: date, **kwargs)` — pasa `fecha_limite` y `**kwargs` a `super().__init__()`; almacena `self._repo = repo`
  - Propiedad: `fuente` retorna `FUENTE`

- [ ] 2.4 Implementar método privado `_parsear_fecha(self, text: str) -> date | None`:
  ```python
  match = re.search(r'(\d+)\s+de\s+(\w+)\s+de\s+(\d{4})', text)
  if not match:
      return None
  dia, mes_nombre, anio = int(match.group(1)), match.group(2).lower(), int(match.group(3))
  mes = MESES.get(mes_nombre)
  if mes is None:
      return None
  return date(anio, mes, dia)
  ```

- [ ] 2.5 Implementar método privado `_url_pagina(self, pagina: int) -> str`:
  ```python
  return SECCION_URL if pagina == 0 else f"{SECCION_URL}/{pagina}"
  ```

- [ ] 2.6 Implementar método privado `_links_listado(self, html: str) -> list[str]`:
  ```python
  soup = BeautifulSoup(html, "html.parser")
  anchors = soup.find_all('a', href=re.compile(r'n\d+$'))
  urls = []
  for a in anchors:
      href = a['href']
      if not href.startswith('http'):
          href = BASE_URL + href
      if href not in urls:
          urls.append(href)
  return urls
  ```

- [ ] 2.7 Implementar método privado `_parsear_articulo(self, url: str, html: str) -> RawArticle | None`:
  ```python
  soup = BeautifulSoup(html, "html.parser")

  # Fecha
  date_tag = soup.find('span', class_='news-headline__date')
  fecha = self._parsear_fecha(date_tag.get_text()) if date_tag else None
  if fecha is None or fecha < self.fecha_limite:
      return None

  # Título
  h1 = soup.find('h1', class_='news-headline__title')
  titulo = h1.get_text(strip=True) if h1 else ""

  # Contenido
  content_div = soup.find('div', class_=lambda c: c and 'col-12' in c and 'col-lg-8' in c)
  if content_div is None:
      return None
  raw_html = str(content_div)
  parrafos = [
      p.get_text(strip=True)
      for p in content_div.find_all('p')
      if 'Copyright' not in p.get_text() and 'Sumate al Canal' not in p.get_text()
  ]
  contenido = "\n\n".join(p for p in parrafos if p)

  return RawArticle(
      url=url,
      titulo=titulo,
      contenido=contenido,
      contenido_crudo=raw_html,
      fecha=fecha,
      fuente=FUENTE,
  )
  ```

- [ ] 2.8 Implementar `scrape(self) -> Iterator[RawArticle]` como generator:
  ```python
  for pagina in range(MAX_PAGINAS):
      url_pag = self._url_pagina(pagina)
      html_listado = self._get(url_pag)
      urls = self._links_listado(html_listado)
      if not urls:
          break  # fin de paginación

      parar = False
      for url_art in urls:
          if self._repo.existe(url_art):
              continue  # REQ-SCR-02: no hacer GET si ya existe

          html_art = self._get(url_art)
          articulo = self._parsear_articulo(url_art, html_art)

          if articulo is None:
              continue
          if articulo.fecha < self.fecha_limite:
              parar = True
              break  # REQ-SCR-01: detener al encontrar artículo fuera del límite

          yield articulo

      if parar:
          break
  ```

- [ ] 2.9 Verificar que no hay sentencias `return [...]` ni `list(...)` acumulando artículos en `scrape()` — debe ser un generator puro con `yield`

## 3. Tests del subpaquete `scrapers`

- [ ] 3.1 Crear `tests/scrapers/__init__.py` (vacío) si no existe

- [ ] 3.2 Crear `tests/scrapers/test_todojujuy.py` con las siguientes importaciones y fixtures locales:
  ```python
  from pathlib import Path
  from datetime import date
  from unittest.mock import MagicMock
  import pytest
  from femiscraper.scrapers.todojujuy import TodoJujuyScraper
  from femiscraper.storage.repository import GuardarResult, NoticiaRepository

  FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "todojujuy"
  ```

- [ ] 3.3 Implementar `test_parsear_links_listado`:
  ```python
  def test_parsear_links_listado():
      """Unitario: _links_listado extrae URLs con patrón n\d+$."""
      html = (FIXTURES / "listado.html").read_text(encoding="utf-8")
      repo_mock = MagicMock(spec=NoticiaRepository)
      scraper = TodoJujuyScraper(
          repo=repo_mock,
          fecha_limite=date(2025, 1, 1),
          delay_articulo=0,
          delay_pagina=0,
      )
      urls = scraper._links_listado(html)
      assert len(urls) >= 1
      assert all(re.search(r'n\d+$', u) for u in urls)
  ```

- [ ] 3.4 Implementar `test_parsear_articulo`:
  ```python
  def test_parsear_articulo():
      """Unitario: _parsear_articulo extrae todos los campos de RawArticle."""
      html = (FIXTURES / "articulo.html").read_text(encoding="utf-8")
      repo_mock = MagicMock(spec=NoticiaRepository)
      scraper = TodoJujuyScraper(
          repo=repo_mock,
          fecha_limite=date(2025, 1, 1),
          delay_articulo=0,
          delay_pagina=0,
      )
      url = "https://www.todojujuy.com/nota/test-n12345"
      articulo = scraper._parsear_articulo(url, html)

      assert articulo is not None
      assert articulo.url == url
      assert articulo.fuente == "todojujuy"
      assert articulo.titulo != ""
      assert articulo.contenido != ""
      assert "Copyright" not in articulo.contenido
      assert "Sumate al Canal" not in articulo.contenido
      assert articulo.fecha == date(2025, 3, 15)
      assert articulo.contenido_crudo != ""
  ```

- [ ] 3.5 Implementar `test_parsear_fecha_formato_espanol`:
  ```python
  def test_parsear_fecha_formato_espanol():
      """Unitario: _parsear_fecha interpreta correctamente fechas en español."""
      repo_mock = MagicMock(spec=NoticiaRepository)
      scraper = TodoJujuyScraper(
          repo=repo_mock,
          fecha_limite=date(2025, 1, 1),
          delay_articulo=0,
          delay_pagina=0,
      )
      assert scraper._parsear_fecha("8 de mayo de 2025 - 12:16") == date(2025, 5, 8)
      assert scraper._parsear_fecha("31 de diciembre de 2024") == date(2024, 12, 31)
      assert scraper._parsear_fecha("texto sin fecha") is None
  ```

- [ ] 3.6 Implementar `test_integracion_guardar_articulo` (usa fixture `db_session` de `conftest.py`):
  ```python
  def test_integracion_guardar_articulo(db_session, make_raw_article):
      """Integración: artículo parseado de fixture puede guardarse en DB real."""
      from femiscraper.storage.repository import NoticiaRepository, GuardarResult
      from femiscraper.scrapers.todojujuy import TodoJujuyScraper

      repo = NoticiaRepository(db_session)
      html = (FIXTURES / "articulo.html").read_text(encoding="utf-8")
      scraper = TodoJujuyScraper(
          repo=repo,
          fecha_limite=date(2025, 1, 1),
          delay_articulo=0,
          delay_pagina=0,
      )
      url = "https://www.todojujuy.com/nota/integracion-test-n99999"
      articulo = scraper._parsear_articulo(url, html)
      assert articulo is not None

      result, noticia = repo.guardar(articulo)

      assert result == GuardarResult.GUARDADA
      assert noticia is not None
      assert noticia.fuente == "todojujuy"
      assert noticia.clasificacion == "sin_clasificar"
      assert noticia.embeddings_ok is False
  ```

## 4. Lint y verificación

- [ ] 4.1 Correr `uv run ruff check femiscraper/scrapers/todojujuy.py tests/scrapers/test_todojujuy.py` y corregir todos los errores
- [ ] 4.2 Correr `uv run pytest tests/scrapers/test_todojujuy.py -v` con Postgres arriba (`docker compose up -d postgres`) y confirmar que los 4 tests pasan
- [ ] 4.3 Correr `uv run pytest tests/ -v` para confirmar que los tests previos del repositorio (`tests/storage/`) siguen pasando

## 5. Registro en `__init__.py` del subpaquete scrapers

- [ ] 5.1 Si `femiscraper/scrapers/__init__.py` es vacío, dejarlo vacío (el runner importa explícitamente cada scraper — no hace import `*`)
- [ ] 5.2 Confirmar que `from femiscraper.scrapers.todojujuy import TodoJujuyScraper` funciona desde la raíz del repo con `uv run python -c "from femiscraper.scrapers.todojujuy import TodoJujuyScraper; print('OK')"` 
