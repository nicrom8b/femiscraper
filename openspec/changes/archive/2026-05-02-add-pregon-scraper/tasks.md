## 1. Fixture HTML del artículo

- [x] 1.1 Capturar un artículo real de Pregón (URL formato `pregon.com.ar/nota/{id}/`) y guardarlo en `tests/fixtures/html/pregon/articulo.html`
- [x] 1.2 Verificar que el fixture contiene JSON-LD con `datePublished` en formato DD-MM-YYYY, `h1.titulo` y `div.texto`

## 2. Implementación del scraper

- [x] 2.1 Crear `femiscraper/scrapers/pregon.py` con `class PregonScraper(BaseScraper)`; `fuente = "pregon"`. Constantes: `BASE_URL`, `AJAX_URL = "https://www.pregon.com.ar/CalledConsultasExternas.php"`, `SECTION_ID = 91`
- [x] 2.2 Implementar `_links_pagina_inicial(self, html: str) -> list[str]`: `soup.find_all("h4", class_="titulo")` → `enlace.find("a")['href']`
- [x] 2.3 Implementar `_construir_payload(self, ids_vistos: list[int]) -> dict`: `{"action": "Lastest", "ContentsExist": ids_vistos, "quantity": 10, "section": SECTION_ID}`
- [x] 2.4 Implementar `_url_desde_id(self, id: int) -> str`: `f"https://www.pregon.com.ar/nota/{id}/"`
- [x] 2.5 Implementar `_parsear_fecha_dd_mm_yyyy(self, fecha_str: str) -> date`: split por `-`, construir `date(anio, mes, dia)`. Lanzar `ValueError` si el formato no coincide
- [x] 2.6 Implementar `_parsear_articulo(self, url: str, html: str) -> RawArticle | None`: JSON-LD → `datePublished` parseado con `_parsear_fecha_dd_mm_yyyy`; título `h1.titulo`; contenido `div.texto > p`; retornar `None` si fecha falla o JSON-LD inválido
- [x] 2.7 Implementar `scrape(self, repo=None) -> Iterator[RawArticle]`: procesar página inicial; loop AJAX con `ids_vistos` acumulados; verificar `repo.existe(url)` antes de GET; verificar `fecha >= self.fecha_limite`; parar cuando AJAX devuelve lista vacía o todos los artículos del batch están fuera del rango

## 3. Tests unitarios

- [x] 3.1 Crear `tests/scrapers/__init__.py` si no existe
- [x] 3.2 Crear `tests/scrapers/test_pregon.py` con:
  - `test_links_pagina_inicial`: parsea `listado.html` y retorna URLs de artículos de `h4.titulo`
  - `test_construir_payload`: payload tiene `action`, `ContentsExist`, `quantity=10`, `section=91`
  - `test_parsear_fecha_dd_mm_yyyy`: "17-06-2025" → `date(2025, 6, 17)`
  - `test_parsear_fecha_invalida`: formato no DD-MM-YYYY levanta `ValueError`
  - `test_parsear_articulo`: parsea `articulo.html` con todos los campos correctos

## 4. Test de integración

- [x] 4.1 Agregar test con `responses` mockeando página inicial + AJAX + GET artículo + `db_session` verificando persistencia

## 5. Lint y verificación

- [x] 5.1 Correr `uv run ruff check femiscraper/scrapers/pregon.py tests/scrapers/test_pregon.py`
- [x] 5.2 Correr `uv run pytest tests/scrapers/test_pregon.py -v`
