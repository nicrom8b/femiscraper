## Context

URL: `https://www.jujuyaldia.com.ar/category/policiales` (validada 2026-04-19 con UA browser, 6 artículos, 725 KB respuesta).
Sin referencia crashscraper. JSON-LD vacío. Fecha en URL (`/YYYY/MM/DD/slug/`). Paginación WP `/page/N/`.
**Requiere User-Agent browser** — sin él, el servidor devuelve 403/error.

## Goals / Non-Goals

**Goals:**
- Implementar `JujuyAlDiaScraper` con User-Agent browser obligatorio
- Extraer fecha desde URL (sin necesidad de parsear HTML de fecha)
- Tests con fixture del listado (disponible) y artículo a capturar

**Non-Goals:**
- Otras secciones del diario

## Decisions

### D1: User-Agent browser — pasar en constructor

```python
class JujuyAlDiaScraper(BaseScraper):
    def __init__(self, fecha_limite: date, **kwargs):
        # DEFAULT_USER_AGENT ya es browser Chrome — no hay que sobreescribir
        super().__init__(fecha_limite=fecha_limite, **kwargs)
```
`BaseScraper` ya usa `DEFAULT_USER_AGENT` (Chrome) por defecto. El scraper no necesita sobreescribir nada — la convención es que el caller puede pasar un UA distinto, pero el default ya es browser.

### D2: Fecha desde URL

```python
# URL: https://www.jujuyaldia.com.ar/2025/03/15/titulo-nota/
parts = urlparse(url).path.strip('/').split('/')
# parts = ['2025', '03', '15', 'titulo-nota']
if len(parts) >= 3 and parts[0].isdigit():
    fecha = date(int(parts[0]), int(parts[1]), int(parts[2]))
```
Verificar `FECHA_LIMITE` antes de hacer GET al artículo.

### D3: Selector de artículos — `article.l-post.small-post`

Inferido del snapshot. Extraer `a['href']` del link del título dentro del article.

### D4: Paginación WordPress `/page/N/`

Termina cuando la página devuelve 404 o está vacía de artículos. Usar `_session.get()` directamente para capturar 404 sin el retry de `_get()`.

### D5: Contenido del artículo — parsear HTML (JSON-LD vacío)

Título: `h1.entry-title` o `h1` (patrón WP típico).
Contenido: `div.entry-content > p` (patrón WP típico).
`contenido_crudo`: `str(content_div)`.

### D6: `repo.existe(url)` antes de GET

REQ-SCR-02. La URL se conoce del listado → verificar antes del GET al artículo.

## Risks / Trade-offs

- **725 KB por página** — respuesta pesada. El parser BS4 puede ser lento. El fixture de test debe ser un subconjunto reducido.
- **User-Agent verificado en tests de integración** — los tests unitarios no hacen HTTP real, pero el test de integración debe usar el UA correcto.

## Migration Plan

Sin migración. Aditivo.
