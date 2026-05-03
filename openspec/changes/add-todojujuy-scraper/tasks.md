## 1. Fixture HTML del artículo

- [x] 1.1 Verificar que `tests/fixtures/html/todojujuy/listado.html` existe (capturado por `validate-sources`). Si falta, capturarlo con `uv run python scripts/validate_sources.py` o con `curl -A "<UA>" https://www.todojujuy.com/policiales -o tests/fixtures/html/todojujuy/listado.html`
- [x] 1.2 Inspeccionar `listado.html` y confirmar que `soup.find_all('a', href=re.compile(r'n\d+$'))` retorna al menos 1 elemento con href válido
- [x] 1.3 Crear `tests/fixtures/html/todojujuy/articulo.html` con HTML mínimo representativo que incluya:
  - `<span class="news-headline__date">15 de marzo de 2025 - 10:30</span>`
  - `<h1 class="news-headline__title">Título de prueba del artículo</h1>`
  - `<div class="col-12 col-lg-8"><p>Párrafo de contenido uno.</p><p>Párrafo de contenido dos.</p><p>Copyright © Todo Jujuy</p><p>Sumate al Canal de WhatsApp</p></div>`
  - Usar datos ficticios — no incluir nombres reales ni datos identificatorios de víctimas

## 2. Scraper `femiscraper/scrapers/todojujuy.py`

- [x] 2.1 Crear el archivo `femiscraper/scrapers/todojujuy.py` con imports:
  ```python
  import re
  from datetime import date
  from typing import Iterator
  from bs4 import BeautifulSoup
  from femiscraper.scrapers.base import BaseScraper, RawArticle
  from femiscraper.storage.repository import NoticiaRepository
  ```

- [x] 2.2 Definir constantes del módulo:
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

- [x] 2.3 Implementar `class TodoJujuyScraper(BaseScraper)` con:
  - Constructor: `__init__(self, repo: NoticiaRepository, fecha_limite: date, **kwargs)` — pasa `fecha_limite` y `**kwargs` a `super().__init__()`; almacena `self._repo = repo`
  - Propiedad: `fuente` retorna `FUENTE`

- [x] 2.4 Implementar método privado `_parsear_fecha(self, text: str) -> date | None`

- [x] 2.5 Implementar método privado `_url_pagina(self, pagina: int) -> str`

- [x] 2.6 Implementar método privado `_links_listado(self, html: str) -> list[str]`

- [x] 2.7 Implementar método privado `_parsear_articulo(self, url: str, html: str) -> RawArticle | None`

- [x] 2.8 Implementar `scrape(self) -> Iterator[RawArticle]` como generator

- [x] 2.9 Verificar que no hay sentencias `return [...]` ni `list(...)` acumulando artículos en `scrape()` — debe ser un generator puro con `yield`

## 3. Tests del subpaquete `scrapers`

- [x] 3.1 Crear `tests/scrapers/__init__.py` (vacío) si no existe

- [x] 3.2 Crear `tests/scrapers/test_todojujuy.py` con las siguientes importaciones y fixtures locales

- [x] 3.3 Implementar `test_parsear_links_listado`

- [x] 3.4 Implementar `test_parsear_articulo`

- [x] 3.5 Implementar `test_parsear_fecha_formato_espanol`

- [x] 3.6 Implementar `test_integracion_guardar_articulo`

## 4. Lint y verificación

- [x] 4.1 Correr `uv run ruff check femiscraper/scrapers/todojujuy.py tests/scrapers/test_todojujuy.py` y corregir todos los errores
- [x] 4.2 Correr `uv run pytest tests/scrapers/test_todojujuy.py -v` con Postgres arriba (`docker compose up -d postgres`) y confirmar que los 4 tests pasan
- [x] 4.3 Correr `uv run pytest tests/ -v` para confirmar que los tests previos del repositorio (`tests/storage/`) siguen pasando

## 5. Registro en `__init__.py` del subpaquete scrapers

- [x] 5.1 Si `femiscraper/scrapers/__init__.py` es vacío, dejarlo vacío (el runner importa explícitamente cada scraper — no hace import `*`)
- [x] 5.2 Confirmar que `from femiscraper.scrapers.todojujuy import TodoJujuyScraper` funciona desde la raíz del repo con `uv run python -c "from femiscraper.scrapers.todojujuy import TodoJujuyScraper; print('OK')"`
