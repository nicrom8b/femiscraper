## Context

URL: `https://portaldelnorte.com/category/policiales` (validada 2026-04-19).
Sin referencia en crashscraper. Estructura inferida del snapshot `tests/fixtures/html/portaldelnorte/listado.html`.
Paginación desconocida — punto crítico a verificar antes de implementar.

## Goals / Non-Goals

**Goals:**
- Implementar `PortalDelNorteScraper` desde cero usando el snapshot como referencia
- Verificar paginación con GET real a `?page=2` al arrancar la implementación
- Tests con fixture del listado (disponible) y artículo a capturar

**Non-Goals:**
- Otras secciones del portal

## Decisions

### D1: Selector de artículos — `div.mvp-post-add-story a`

Inferido del snapshot. Extraer `href` absoluto (las URLs son completas en este sitio).

### D2: Paginación — probar `?page=N` como primera opción

Antes de codificar, verificar con GET manual a `?page=2`. Si devuelve contenido distinto: paginación `?page=N`. Si devuelve el mismo: scroll infinito / AJAX. En ese caso implementar solo la página inicial (documentar limitación).

Alternativa WordPress: `/page/N/` — probar también.

### D3: Fecha — extraer del artículo, no del listado

JSON-LD no disponible en listado (según snapshot). En el artículo: probar JSON-LD primero; fallback a `time[datetime]` o `meta[property="article:published_time"]`. Si ninguno funciona → `dateparser` sobre texto visible de fecha.

### D4: Título y contenido del artículo

Sin referencia previa. Estrategia: JSON-LD `headline` + `articleBody` primero; fallback a `h1` + `div.entry-content > p` (patrón WordPress típico).

### D5: `repo.existe(url)` antes de GET

REQ-SCR-02 — verificar antes de hacer GET al artículo.

## Risks / Trade-offs

- **Paginación desconocida** → riesgo principal. Si es AJAX sin endpoint público, el scraper solo puede procesar la primera página. Documentar esto si ocurre.
- **Sin patrón previo** → los selectores pueden ser incorrectos. El test con fixture de artículo real valida esto antes de integración.

## Open Questions

- ¿Qué tipo de paginación usa? (`?page=N`, `/page/N/`, AJAX, scroll infinito)
- ¿JSON-LD disponible en artículos?

## Migration Plan

Sin migración. Aditivo.
