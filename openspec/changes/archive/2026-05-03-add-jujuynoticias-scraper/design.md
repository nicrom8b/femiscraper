## Context

La infraestructura central está implementada: `BaseScraper`, `RawArticle`, `NoticiaRepository`, Alembic y `tests/conftest.py` están todos disponibles desde el change `add-core-infrastructure`. El fixture `tests/fixtures/html/jujuynoticias/listado.html` fue capturado durante `validate-sources` (2026-04-19) y ha sido inspeccionado. El scraper de Somos Jujuy establece el patrón de referencia para los scrapers nuevos.

Hallazgos del fixture `listado.html`:
- Los artículos aparecen dentro de `div.vw-post-box` con enlace en `a.vw-post-box__link[href]`
- La URL de cada artículo contiene la fecha: `https://www.jujuynoticias.com.ar/YYYY/MM/DD/slug/`
- También hay `<time itemprop="datePublished" datetime="YYYY-MM-DDTHH:MM:SS-03:00">` en cada post-box, como alternativa confiable para extraer la fecha
- El JSON-LD es un `CollectionPage` sin artículos individuales — no útil para extracción
- El main content de la categoría está vacío en el HTML estático; los artículos se renderizan por un widget de slider/isotope via JS
- No hay paginación HTML visible (`vw-pagination` existe como clase CSS pero sin elementos HTML en el body)
- `ajaxurl` presente: `https://www.jujuynoticias.com.ar/wp-admin/admin-ajax.php`
- Es un WordPress con tema "Jujuy" (presso), versión 3.3.11

## Goals / Non-Goals

**Goals:**
- Implementar `JujuyNoticiasScraper` que cumpla REQ-SCR-01 a REQ-SCR-06
- Proveer los tres tests requeridos por REQ-TEST-01 con DB real para el de integración
- Establecer una estrategia robusta de paginación dado que el HTML no muestra paginación estática

**Non-Goals:**
- Scrapers de otros medios
- Scraping de otras secciones de jujuynoticias.com.ar
- Autenticación / sesiones WordPress
- ScraperRunner (change separado)

## Decisions

### D1: Fecha extraída de la URL del artículo, con fallback al atributo `datetime` del `<time>` en el listado

**Decisión:** Extraer fecha de la URL con `re.search(r"/(\d{4})/(\d{2})/(\d{2})/", url)`. Si el regex no coincide, usar `<time itemprop="datePublished">` del post-box del listado (atributo `datetime`, formato ISO).

**Por qué:** La URL es la fuente más directa y no requiere parseo de HTML adicional ni visita al artículo. El `<time>` del listado es el fallback inmediato disponible sin GET extra. Ambas fuentes son confiables: la fecha en la URL la pone WordPress al publicar.

**Alternativa descartada:** Parsear la fecha del artículo individual vía JSON-LD — en jujuynoticias.com.ar el JSON-LD es CollectionPage; cada artículo podría tener su propio JSON-LD NewsArticle, pero requiere un GET que se puede evitar.

### D2: Paginación — probar WordPress `/page/N/` primero; WP REST API como fallback documentado

**Decisión:** Iterar `https://jujuynoticias.com.ar/category/policiales/page/{N}/` (WordPress estándar). Detectar fin de paginación cuando la respuesta devuelva 0 artículos (`soup.select("div.vw-post-box a.vw-post-box__link")` vacío) o cuando HTTP devuelva 404. Si en pruebas manuales `/page/2/` devuelve el mismo contenido que `/page/1/` (señal de que los artículos se cargan solo por JS), documentar el problema y usar el endpoint WP REST API: `GET /wp-json/wp/v2/posts?categories=6&per_page=9&page=N&_fields=link,date`.

**Por qué:** El fixture muestra carga isotope/packery JS y un ajaxurl, lo que sugiere que el contenido principal de la categoría puede estar cargado por JS. Sin embargo, WordPress siempre genera también el HTML server-side para la URL de categoría con paginación — a veces el tema sobreescribe solo con CSS. La única forma de confirmar es hacer un GET real a `/page/2/`.

**Estrategia de fallback (WP REST API):**
```python
BASE_API = "https://www.jujuynoticias.com.ar/wp-json/wp/v2/posts"
params = {"categories": 6, "per_page": 9, "page": page, "_fields": "link,date"}
resp = self._session.get(BASE_API, params=params)
# Fin de paginación: resp.status_code == 400 (WP devuelve 400 cuando page > total_pages)
```

**Alternativa descartada:** Selenium/Playwright — fuera de scope del stack Python+requests del proyecto.

### D3: Extracción de contenido del artículo — `div.vw-post-content > p` con fallback a `article > p`

**Decisión:** En el artículo individual, buscar `soup.select("div.vw-post-content p")`. Si está vacío, intentar `soup.select("article p")`. El `contenido_crudo` es `str(soup.select_one("div.vw-post-content") or soup.select_one("article"))`.

**Por qué:** El tema "presso/Jujuy" usa la clase `vw-post-content` para el cuerpo del artículo (confirmado por la CSS del fixture). El fallback `article` cubre cambios de tema futuros.

**Alternativa descartada:** JSON-LD `articleBody` — el JSON-LD del listado es CollectionPage; los artículos individuales deben inspeccionarse en `articulo.html` antes de confirmar si tienen NewsArticle con `articleBody`.

### D4: Extracción de título — `h1.vw-post-title` con fallback a `h1`

**Decisión:** `soup.select_one("h1.vw-post-title") or soup.select_one("h1")`, luego `.get_text(strip=True)`.

**Por qué:** La clase `vw-post-title` es específica del tema presso para el `<h1>` del artículo (visible en el listado: `<h1 class="vw-post-title">`). Si el artículo usa otra clase, el fallback `h1` garantiza siempre obtener un título.

### D5: `repo` inyectado en `scrape()` — alineado con el patrón del proyecto

**Decisión:** `scrape()` acepta `repo: NoticiaRepository` como parámetro (igual que el patrón de `somosjujuy`), llama `repo.existe(url)` antes de cada GET a un artículo.

**Por qué:** REQ-SCR-02 exige verificar existencia antes del GET. Inyectar el repo sigue el mismo patrón que los otros scrapers del proyecto.

### D6: Stop de paginación — doble condición

**Decisión:** Detener la paginación cuando:
1. La página devuelve 0 artículos (HTTP 404 o lista vacía), O
2. Todos los artículos de la página tienen `fecha < FECHA_LIMITE`

Si solo algunos artículos de la página superan el límite, yieldear solo los válidos y continuar a la siguiente página. Si todos son anteriores, detener.

**Por qué:** Los artículos en la página de categoría no siempre están en orden estrictamente cronológico decreciente (el slider/widget puede reordenar por popularidad o edición). Procesar toda la página y verificar cada artículo antes de decidir el stop es más robusto.

## Risks / Trade-offs

- **Paginación AJAX:** si `/page/N/` no funciona para pasar de página, la implementación necesita usar el WP REST API (category ID `6` para "policiales" — confirmado por el link RSS del fixture: `/wp-json/wp/v2/categories/6`). Esto requiere un GET adicional de validación antes de implementar.
- **Fixture artículo ausente:** `tests/fixtures/html/jujuynoticias/articulo.html` no existe aún — debe capturarse manualmente antes de escribir los tests. El implementador debe hacer `GET` a cualquier artículo del fixture de listado y guardar el HTML.
- **Cambio de theme:** el tema "Jujuy" (presso 3.3.11) está pinado pero puede actualizarse. Los selectores `vw-post-box`, `vw-post-content` son del tema. Si el selector falla, el fallback `article > p` provee resiliencia.

## Migration Plan

No hay cambios de schema ni migraciones Alembic. Solo código nuevo:

1. Capturar `tests/fixtures/html/jujuynoticias/articulo.html` (GET a cualquier artículo del listado)
2. Verificar manualmente si `GET /category/policiales/page/2/` devuelve artículos distintos
3. Implementar `femiscraper/scrapers/jujuynoticias.py`
4. Escribir `tests/scrapers/test_jujuynoticias.py`
5. `uv run pytest tests/scrapers/test_jujuynoticias.py -v`
6. `uv run ruff check femiscraper/scrapers/jujuynoticias.py tests/scrapers/test_jujuynoticias.py`

## Open Questions

- **¿`/page/N/` funciona?** — Verificar con GET real antes de implementar. Si no, usar WP REST API con `categories=6`.
- **¿El artículo tiene JSON-LD NewsArticle?** — Confirmar al capturar `articulo.html`. Si existe con `articleBody`, usar en lugar de parsear párrafos.
