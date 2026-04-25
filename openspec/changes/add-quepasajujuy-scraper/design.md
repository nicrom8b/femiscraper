## Context

La infraestructura central (BaseScraper, RawArticle, NoticiaRepository, conftest.py) fue implementada en el change `add-core-infrastructure`. Qué Pasa Jujuy es un portal WordPress estándar. El snapshot `tests/fixtures/html/quepasajujuy/listado.html` confirma:

- Selector de artículos en listado: `article.item.news.withlink`
- URLs de artículos: relativas, forma `/policiales/<slug>/`
- JSON-LD: presente pero solo describe la sección (`@type: WebPage`) — no útil para metadatos del artículo individual
- Fecha de publicación: se espera encontrarla en el artículo individual (elemento `time[datetime]` o meta `article:published_time`)
- Título en listado: elemento `h2` o `h3` dentro del `article`
- Paginación: no visible en el snapshot (solo 5 artículos); se asume parámetro `?page=N` estándar de WordPress

Stack: Python 3.13, requests, BeautifulSoup4. Sin dependencias nuevas.

## Goals / Non-Goals

**Goals:**
- Implementar `QuePasaJujuyScraper` siguiendo exactamente la interfaz de `BaseScraper` (REQ-SCR-01 a REQ-SCR-06)
- Verificar `repo.existe(url)` antes de cada GET al artículo (REQ-SCR-02)
- Detener paginación al encontrar artículo con `fecha < FECHA_LIMITE` (REQ-SCR-01)
- Tests unitarios y de integración según REQ-TEST-01 y REQ-TEST-02

**Non-Goals:**
- Clasificación NLP (F3)
- Cambios al schema de DB
- Implementar otros scrapers

## Decisions

### D1: Paginación con `?page=N` — iterar hasta página vacía o fecha límite

**Decisión:** el scraper itera `?page=1`, `?page=2`, … Para cada página, si no se encuentran `article.item.news.withlink`, se asume fin de paginación y se detiene. Si todos los artículos de la página tienen `fecha < FECHA_LIMITE`, también se detiene.

**Por qué:** el snapshot muestra una sola página con 5 artículos; sin evidencia de otro mecanismo de paginación en WordPress. El parámetro `?page=N` es el estándar de WP (alternativa es `/page/N/`; ambos se documentan como fallback).

**Alternativa descartada:** `/page/N/` como path — se prueba si `?page=N` devuelve 404 o contenido idéntico a la primera página (señal de que no hay más páginas).

### D2: URL base y resolución de URLs relativas

**Decisión:** `BASE_URL = "https://www.quepasajujuy.com.ar"`. Las URLs relativas del listado (`/policiales/slug/`) se resuelven con `urllib.parse.urljoin(BASE_URL, href)`.

**Por qué:** el sitio usa hrefs relativos en el listado. `urljoin` maneja correctamente tanto paths relativos como absolutos, sin romper si el sitio ocasionalmente devuelve una URL ya absoluta.

### D3: Extracción de fecha — `time[datetime]` en artículo individual, con fallback a `dateparser`

**Decisión:** al procesar cada artículo:
1. Buscar `<time datetime="...">` — formato ISO 8601, parseo directo con `date.fromisoformat()`
2. Fallback: `<meta property="article:published_time">` o `<meta name="date">`
3. Fallback final: `dateparser.parse(text, languages=["es"])` sobre el texto visible del elemento de fecha

**Por qué:** WordPress estándar usa `<time datetime="...">` con valor ISO. El fallback cubre variaciones de tema. `dateparser` con español maneja formatos como "25 de abril de 2026".

**Alternativa descartada:** JSON-LD — el snapshot confirma que el JSON-LD de la sección es `@type: WebPage` sin fechas de artículo.

### D4: `fuente = "quepasajujuy"` (constante de clase)

**Decisión:** `fuente` retorna el string literal `"quepasajujuy"` — coincide con el ID en `scraping.md`.

### D5: Extracción de contenido — `<div class="post-body">` o `<div class="entry-content">`

**Decisión:** en el artículo individual, buscar el bloque de contenido como `div.post-body`, `div.entry-content`, o `div.td-post-content` (clases comunes en temas WordPress). Extraer texto con `get_text(separator="\n", strip=True)`. El HTML completo se guarda en `contenido_crudo`.

**Por qué:** sin fixture de artículo individual disponible, se usa la heurística estándar de WordPress. Si el selector falla en ejecución real, el test de integración lo detecta.

### D6: `repo.existe(url)` antes del GET al artículo

**Decisión:** llamar `repo.existe(url)` entre el listado y el GET al artículo completo. Si existe, hacer `continue` sin GET.

**Por qué:** REQ-SCR-02 lo exige explícitamente. Evita requests innecesarios en ejecuciones incrementales.

## Risks / Trade-offs

- **Paginación desconocida:** si el sitio usa AJAX para cargar más artículos, `?page=N` no funcionará. El test de integración con fecha límite amplia lo detectará. Mitigación: loguear con WARNING cuando la primera página tiene exactamente N artículos (posible paginación incompleta) para alertar al operador.

- **Selector de contenido en artículo sin fixture:** sin un snapshot del artículo individual, el selector de `div.entry-content` es una suposición razonable pero no verificada. Mitigación: si el campo `contenido` queda vacío, el `guardar()` devuelve `INVALIDA` (campo NOT NULL) — el test de integración lo captura.

- **Tema WordPress puede cambiar:** el sitio puede actualizar su tema y cambiar clases CSS. Mitigación: los tests unitarios con fixtures capturan roturas futuras cuando se actualicen los snapshots.

## Migration Plan

No hay cambios de schema. Pasos:

1. Verificar que Postgres está corriendo: `docker compose up -d postgres`
2. Implementar `femiscraper/scrapers/quepasajujuy.py`
3. Crear fixture de artículo en `tests/fixtures/html/quepasajujuy/articulo.html`
4. Implementar `tests/scrapers/test_quepasajujuy.py`
5. Correr tests: `uv run pytest tests/scrapers/test_quepasajujuy.py -v`
6. Lint: `uv run ruff check femiscraper/scrapers/quepasajujuy.py tests/scrapers/test_quepasajujuy.py`

## Open Questions

- **Paginación exacta:** ¿usa el sitio `?page=N` o `/page/N/`? Se determina en tiempo de implementación probando con el sitio real.
- **Selector de contenido en artículo:** ¿`div.post-body`, `div.entry-content` u otro? Se determina obteniendo un artículo real durante la implementación del fixture.
