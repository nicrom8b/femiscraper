## Context

El repositorio tiene `femiscraper/scrapers/base.py` con `BaseScraper` y `RawArticle` implementados.
La fixture `tests/fixtures/html/eltribuno/listado.html` existe (snapshot de validate-sources).

El patrón de El Tribuno fue validado el 2026-04-19: los selectores de crashscraper-patterns.md
siguen funcionando sin divergencias. La URL canónica es `https://www.eltribuno.com/jujuy/policiales`.

## Goals / Non-Goals

**Goals:**
- Implementar `ElTribunoScraper` siguiendo exactamente el patrón de crashscraper-patterns.md
- Fecha extraída de la URL del artículo (no del HTML)
- Detener la paginación cuando la fecha del artículo es anterior a `fecha_limite`
- Verificar `repo.existe(url)` antes de hacer GET al artículo (REQ-SCR-02)
- Tests unitarios con HTML fixtures y test de integración con Postgres real

**Non-Goals:**
- Clasificación o análisis del contenido (F3)
- Cambios a BaseScraper o infraestructura compartida
- Scraper runner (change #13)

## Decisions

### D1: Fecha extraída de la URL del artículo, no del HTML

**Decisión:** el método `_extraer_fecha_url(url)` parsea la URL usando el patrón `YYYY-M-D-...` del slug final.

```python
def _extraer_fecha_url(self, url: str) -> date | None:
    try:
        slug = url.rstrip("/").split("/")[-1]
        parts = slug.split("-")
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except (IndexError, ValueError):
        return None
```

**Por qué:** la fecha en el HTML de El Tribuno no está en un elemento semántico confiable.
La URL tiene formato `YYYY-M-D-HH-MM-SS-slug` que siempre está presente y es parseable.
Es el mismo patrón documentado en crashscraper-patterns.md.

**Alternativa descartada:** buscar `<time>` o meta tags — no siempre presentes; la URL es más confiable.

### D2: Verificar `fecha < fecha_limite` en la página de listado, antes de GET al artículo

**Decisión:** para cada link en la página de listado se extrae la fecha de la URL.
Si `fecha < self.fecha_limite`, se detiene la paginación (no solo se salta el artículo).

**Por qué:** REQ-SCR-01 dice "UNTIL encontrar un artículo con fecha < fecha_limite".
En El Tribuno, los artículos en el listado están ordenados cronológicamente de más nuevo a más viejo,
por lo que el primer artículo con fecha < fecha_limite indica que no hay más artículos útiles.

**Consecuencia:** el scraper hace `return` al encontrar el primer artículo fuera de rango,
lo que detiene el generator y la paginación.

### D3: Verificar `repo.existe(url)` antes de GET al artículo completo

**Decisión:** `scrape()` recibe `repo: NoticiaRepository` como argumento opcional,
y llama `repo.existe(url)` antes de hacer GET al artículo completo.
Si el URL ya existe, salta sin GET (REQ-SCR-02).

**Alternativa considerada:** no recibir repo y hacer siempre GET. Descartada porque
viola REQ-SCR-02 y desperdicia requests en re-scrapers.

**Firma:**
```python
def scrape(self, repo: NoticiaRepository | None = None) -> Iterator[RawArticle]:
```

Cuando `repo` es `None` (en tests unitarios que no necesitan DB), no verifica existencia.

### D4: Selectores HTML con fallback

**Decisión:** para los links del listado, probar en orden:
1. `soup.find_all('article')` → `item.find('a')['href']`
2. `soup.find_all(class_='article-item')` → `item.find('a')['href']`

Para título en el listado:
1. `item.find('h2')`
2. `item.find('h3')`
3. `item.find(class_='title')`

**Por qué:** crashscraper-patterns.md documenta ambas variantes de selector.
El fallback hace el scraper más robusto ante cambios menores de template.

### D5: Contenido del artículo — párrafos del `<article>`

**Decisión:**
```python
article = soup.find('article')
contenido_crudo = str(article)
paragraphs = article.find_all('p')
contenido = "\n\n".join(p.get_text().strip() for p in paragraphs if p.get_text().strip())
```

**Por qué:** patrón directo de crashscraper-patterns.md. Los `<p>` vacíos se filtran.

### D6: Paginación — detener en artículo anterior a `fecha_limite` o en página vacía

**Decisión:** dos condiciones de parada:
1. Página sin artículos detectados (`len(links) == 0`) → fin de contenido
2. Primer artículo con `fecha < fecha_limite` → `return` (detiene todo el generator)

**URL de paginación:**
```python
BASE = "https://www.eltribuno.com/jujuy/policiales"
url_listado = BASE if pagina == 1 else f"{BASE}/{pagina}"
```

### D7: Test de integración usa `db_session` del conftest existente

**Decisión:** el test de integración importa el fixture `db_session` de `tests/conftest.py`
(ya implementado en `add-core-infrastructure`) y crea un `NoticiaRepository` real.

**Por qué:** consistencia con el patrón del proyecto; evita duplicar setup de DB.

## Risks / Trade-offs

- **Cambios de template HTML en producción:** El Tribuno puede cambiar la clase CSS del artículo entre el snapshot y la ejecución real. Mitigación: el fallback D4 cubre variantes; el snapshot se puede actualizar con `validate-sources` si cambia.
- **URLs sin fecha parseable:** el método `_extraer_fecha_url` retorna `None`; el artículo se descarta y se cuenta como inválido. Probabilidad baja (el patrón de URL es consistente en El Tribuno desde 2024).
- **Página de listado sin artículos en una paginación intermedia:** puede ocurrir si hay huecos en la numeración. El scraper simplemente avanza a la siguiente página si la lista de links está vacía (loop continúa con `pagina += 1`, no con `break`). Si fueran 3 páginas vacías consecutivas, sí se detiene (ver D6).

## Open Questions

_(ninguna — el patrón está validado y las decisiones tomadas)_
