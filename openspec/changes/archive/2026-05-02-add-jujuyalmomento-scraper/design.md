## Context

URL: `https://www.jujuyalmomento.com/contenidos/policiales.html` (validada 2026-04-19, 125 links).
Patrón crashscraper disponible. JSON-LD expone `articleBody` directamente — el scraper más simple del corpus en cuanto a extracción de contenido.

## Goals / Non-Goals

**Goals:**
- Implementar `JujuyAlMomentoScraper` siguiendo el patrón crashscraper
- Tests con fixture HTML real del listado (ya en `tests/fixtures/html/jujuyalmomento/listado.html`) y fixture de artículo a capturar

**Non-Goals:**
- Manejo de artículos de opinión o secciones distintas a policiales
- Retry personalizado (ya lo maneja `BaseScraper._get()`)

## Decisions

### D1: JSON-LD como fuente primaria (título, fecha, contenido)

`articleBody` en JSON-LD ya contiene texto limpio — no hace falta parsear párrafos. Esto es único entre los medios del corpus. Fallback: `div.article-body` o `div.article-content` → párrafos para `contenido_crudo`.

### D2: JSON-LD puede ser lista o dict

```python
if isinstance(json_data, list):
    news = next((i for i in json_data if i.get('@type') == 'NewsArticle'), None)
else:
    news = json_data if json_data.get('@type') == 'NewsArticle' else None
```
Artículo sin JSON-LD válido → descartar (contar como inválido).

### D3: Links del listado por patrón `-n` en URL

`soup.select('a[href*="-n"]')` — los artículos de Jujuy al Momento tienen ID numérico con prefijo `-n` en la URL. Deduplicar con `dict.fromkeys()` para preservar orden.

### D4: Paginación `?page=N`

Página 1 sin parámetro, resto con `?page=N`. Detener cuando: (a) página vacía de links, (b) fecha del primer artículo < `FECHA_LIMITE`.

### D5: `repo.existe(url)` antes de GET al artículo

REQ-SCR-02: verificar existencia antes de hacer GET. `repo` se inyecta como parámetro de `scrape()`.

## Risks / Trade-offs

- **JSON-LD puede faltar o estar malformado** → artículo descartado como inválido. Riesgo bajo dado el volumen validado.
- **125 links en página 1** sugiere que puede haber pocas páginas — el corpus puede ser pequeño.

## Migration Plan

Sin migración de datos. El scraper es aditivo.
