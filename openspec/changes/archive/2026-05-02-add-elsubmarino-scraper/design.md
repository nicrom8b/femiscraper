## Context

URL: `https://elsubmarinojujuy.com.ar/tag/policial/` (validada 2026-04-19, 2 links en snapshot).
El dominio cambió de `elsubmarino.net` a `elsubmarinojujuy.com.ar` — URL ya corregida en `scraping.md`.
Particularidad: la fecha está disponible en el listado (`span.tie-date`), por lo que se puede verificar `FECHA_LIMITE` sin hacer GET al artículo.

## Goals / Non-Goals

**Goals:**
- Implementar `ElSubmarinoScraper` con verificación de fecha en el listado antes de GET
- Usar `dateparser` para fechas en español
- Tests con fixture del listado (disponible) y artículo a capturar

**Non-Goals:**
- Otras tags/secciones del sitio

## Decisions

### D1: Verificar fecha en listado antes de GET (eficiencia)

`span.tie-date` tiene la fecha en el listado. Parsear con `dateparser.parse(text, languages=['es'])` y verificar `< FECHA_LIMITE` antes de hacer GET al artículo. Si la fecha falla el parse → tratar como artículo a procesar (conservador).

### D2: Paginación `page/N/` con stop en 404

```python
url = f"{BASE_URL}page/{pagina}/"
response = self._session.get(url, timeout=self.timeout)
if response.status_code == 404:
    break
```
`_get()` lanza `RuntimeError` en 4xx después de retries — usar `_session.get()` directamente para capturar 404 sin retry.

### D3: Selector de artículos en listado

`div.post-listing article.item-list` → `h2.post-title a['href']` para URL, `span.tie-date` para fecha.

### D4: Contenido del artículo

`div.entry > p` — filtrar párrafos vacíos. Título: `h1.post-title`.

### D5: `dateparser` con `languages=['es']`

Evitar el overhead de detección automática de idioma. El sitio es consistentemente en español.

## Risks / Trade-offs

- **Solo 2 links en snapshot** — el sitio puede tener poco volumen o la sección tag/policial ser nueva. El test de integración puede dar pocos resultados.
- **`dateparser` puede fallar** fechas en formatos no estándar → descartar artículo con log de warning.

## Migration Plan

Sin migración. Aditivo.
