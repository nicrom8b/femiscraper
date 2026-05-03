## Context

El change `add-core-infrastructure` está completo: `BaseScraper`, `RawArticle`, `NoticiaRepository` y Alembic están operativos. El fixture `tests/fixtures/html/somosjujuy/listado.html` fue capturado durante el change `validate-sources` (2026-04-19) y confirma que la URL `https://www.somosjujuy.com.ar/policiales/` responde HTTP 200 con 39 matches del selector `a[href*="/policiales/"]`.

Este design cubre todas las decisiones de implementación de `SomosJujuyScraper` partiendo de los patrones documentados en `crashscraper-patterns.md §Somos Jujuy`.

Stack activo: Python 3.13, uv, BeautifulSoup4, requests, python-dateutil, dateparser, pytest, responses.

## Goals / Non-Goals

**Goals:**
- Implementar `SomosJujuyScraper` que extiende `BaseScraper` con `fuente = "somosjujuy"`
- Respetar todos los invariantes de `BaseScraper`: generator, FECHA_LIMITE, REQ-SCR-01 a REQ-SCR-06
- Tests unitarios de parsing (sin red) y test de integración con DB real (Postgres)
- Fixture `articulo.html` con HTML real para test determinístico

**Non-Goals:**
- No implementar scrapers de otros medios
- No modificar `BaseScraper`, `NoticiaRepository` ni el schema de DB
- No implementar el pipeline completo (`ScraperRunner`) — eso es el change `add-scraper-runner`
- No usar Playwright/Selenium — Somos Jujuy no bloquea bots

## Decisions

### D1: Detección de fin de paginación por contenido duplicado

**Decisión:** almacenar `last_page_html: str` entre iteraciones de página. Si `response_text == last_page_html`, break.

**Por qué:** el patrón está documentado en `crashscraper-patterns.md`. Somos Jujuy no emite 404 al superar la última página — devuelve el mismo HTML de la última página válida. La comparación por igualdad de string es O(n) pero suficiente para páginas HTML de ~50–200 KB.

**Alternativa descartada:** contar artículos — si la última página tiene exactamente N artículos, no se detecta el fin. La comparación de contenido es más robusta.

### D2: Filtrado de links con `re.search(r'-n\d+$', href)`

**Decisión:** sobre el resultado de `soup.select('a[href*="/policiales/"]')`, filtrar únicamente los hrefs donde `re.search(r'-n\d+$', href)` retorna truthy. Deduplicar con `dict.fromkeys()` para preservar orden.

**Por qué:** el selector base devuelve también links de navegación (`/policiales/`, `/policiales/?page=2`). El sufijo `-nNNNN` es el ID numérico de artículo en el CMS de Somos Jujuy — todos los artículos lo tienen, ningun link de nav lo tiene. Confirmado en el fixture `listado.html` (39 matches, con el filtro se reducen a artículos reales).

**Alternativa descartada:** `soup.find_all('h2') → a.href` — frágil si el markup de tarjeta cambia.

### D3: Extracción fecha/título vía JSON-LD, con fallback solo para título

**Decisión:**
```python
def _parse_articulo(self, html: str, url: str) -> RawArticle:
    soup = BeautifulSoup(html, "html.parser")
    fecha, titulo = None, None

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, list):
                data = next((d for d in data if d.get("@type") == "NewsArticle"), {})
            if data.get("@type") == "NewsArticle":
                raw_fecha = data.get("datePublished", "")
                if raw_fecha:
                    fecha = date.fromisoformat(raw_fecha[:10])
                titulo = data.get("headline") or titulo
                break
        except (json.JSONDecodeError, ValueError):
            continue

    if titulo is None:
        h1 = soup.find("h1", class_="tit-ficha")
        titulo = h1.get_text(strip=True) if h1 else url.split("/")[-2]
```

**Por qué:** JSON-LD es más estable que el HTML — el CMS puede reestructurar el markup sin tocar el schema LD. `datePublished` es ISO 8601; `[:10]` extrae solo la fecha. El fallback de título cubre el caso de JSON-LD malformado o ausente. No hay fallback de fecha: si JSON-LD no tiene `datePublished` y no hay otra fuente, el artículo se descarta (REQ-PIPE-03).

**Alternativa descartada:** parsear fecha del HTML (`meta[property="article:published_time"]`) — hay un tercer selector posible pero agrega complejidad; la spec pide JSON-LD primero.

### D4: Contenido desde `article.content > p` (no JSON-LD `articleBody`)

**Decisión:** extraer contenido HTML con `soup.find("article", class_="content")`, luego `content_div.find_all("p")` para `contenido` limpio y `str(content_div)` para `contenido_crudo`.

**Por qué:** a diferencia de Jujuy al Momento, el JSON-LD de Somos Jujuy no expone `articleBody` — el texto completo solo está en el HTML. El selector `article.content` está documentado en `crashscraper-patterns.md` y confirmado en el fixture `articulo.html`.

**Alternativa descartada:** `div.entry-content` — ese es el patrón de WordPress estándar, pero Somos Jujuy usa su propio CMS con `article.content`.

### D5: Verificar `repo.existe(url)` antes del GET al artículo

**Decisión:** en `scrape()`, después de recolectar las URLs del listado, para cada URL hacer `if repo.existe(url): continue` antes de llamar a `self._get(url)`.

**Por qué:** REQ-SCR-02. El `_get()` con retry puede tomar hasta 60s si el servidor está lento. Evitar requests innecesarios ahorra tiempo y reduce carga sobre el medio.

**Implementación:**
```python
def scrape(self, repo: NoticiaRepository | None = None) -> Iterator[RawArticle]:
```
`repo` es opcional para mantener la firma compatible con los tests unitarios de parsing (que no necesitan DB).

**Alternativa descartada:** verificar existencia dentro de `guardar()` (ya hace upsert) — eso no evita el GET previo.

### D6: `scrape()` acepta `repo` opcional (no obligatorio)

**Decisión:** firma `scrape(self, repo=None)`. Si `repo is None`, se omite el check de existencia. Esto no viola `BaseScraper.scrape()` (que no toma parámetros) porque Python permite añadir parámetros opcionales en la subclase.

**Por qué:** el runner pasará `repo` en producción; los tests unitarios de parsing no tienen DB y usan `scraper.scrape(repo=None)` o llaman directamente a `_parse_listado` / `_parse_articulo`.

**Alternativa descartada:** inyectar `repo` en el constructor — acoplamiento innecesario; el scraper no debería conocer el repo en su construcción.

### D7: Tests con `responses` para HTTP mock

**Decisión:** usar la librería `responses` (ya en devDependencies) para registrar `responses.add(GET, url, body=html)` en tests unitarios. El test de integración usa `responses` para las páginas de listado/artículo + `db_session` fixture de `conftest.py` para la DB real.

**Por qué:** `responses` permite simular el comportamiento de paginación (primera página con artículos, segunda página con mismo HTML para simular fin) sin red.

**Estructura del test de integración:**
```python
@responses.activate
def test_integracion_somosjujuy(db_session):
    # Registrar listado pág 1 (con artículos), pág 2 (duplicado = fin)
    # Registrar artículo individual
    repo = NoticiaRepository(db_session)
    scraper = SomosJujuyScraper(fecha_limite=date(2025, 1, 1))
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1
    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    # Segunda vuelta: duplicado
    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA
```

## Risks / Trade-offs

- **[Riesgo] JSON-LD malformado o ausente** → Mitigación: bloque `try/except` en el loop de scripts; si ningún `NewsArticle` aparece, `fecha=None` → artículo descartado como inválido (REQ-PIPE-03). El fallback de título evita que la ausencia de JSON-LD cause crash.

- **[Riesgo] El CMS cambia el sufijo `-nNNNN` por otro patrón** → El test unitario de listado falla, lo cual es el comportamiento deseado (detectar regresiones). El fix requiere actualizar el regex y el fixture.

- **[Riesgo] `listado.html` capturado en 2026-04-19 puede estar desactualizado** → Trade-off aceptado: los tests unitarios son determinísticos por diseño. Si el HTML real cambia, el test de integración con responses usando el fixture puede fallar en producción — señal de que hay que recapturar el fixture y revisar los selectores.

- **[Trade-off] `scrape()` con `repo` opcional desvía de la firma abstracta** → Aceptado por practicidad. Si en el futuro se estandariza el patrón, se puede refactorizar `BaseScraper` para aceptar `repo` en todas las firmas o usar inyección por constructor.

## Open Questions

_(ninguna — todos los patrones están documentados y validados en el fixture HTML)_
