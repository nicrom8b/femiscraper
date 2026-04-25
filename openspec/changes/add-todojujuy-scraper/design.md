## Context

La infraestructura (`BaseScraper`, `RawArticle`, `NoticiaRepository`, Alembic) está
implementada y testeada (change `add-core-infrastructure`). El listado HTML de Todo Jujuy
existe en `tests/fixtures/html/todojujuy/listado.html` (capturado por `validate-sources`
el 2026-04-19; 43 links de artículo detectados con el patrón `a[href*="n\d+$"]`).

El patrón HTML de `crashscraper-patterns.md` está confirmado: paginación numérica en ruta,
links con `n\d+$`, fecha en `span.news-headline__date`, título en `h1.news-headline__title`,
contenido en `div.col-12.col-lg-8 > p`.

## Goals / Non-Goals

**Goals:**
- Implementar `TodoJujuyScraper` siguiendo exactamente el patrón documentado en
  `crashscraper-patterns.md` para Todo Jujuy
- Tests unitarios de parsing que sean determinísticos (basados en fixtures HTML locales)
- Test de integración que valide el flujo completo con Postgres real
- `scrape()` como generator; nunca acumular en lista

**Non-Goals:**
- Scrapers de otros medios
- Pipeline cleaner/normalizer (change `add-runner`)
- CLI / `main.py`
- Manejo de cambios de dominio futuros (se cubre en el próximo `validate-sources`)

## Decisions

### D1: Fecha extraída por regex manual, sin `dateparser`

**Decisión:** usar `re.search(r'(\d+)\s+de\s+(\w+)\s+de\s+(\d{4})', date_text)` con
diccionario de meses en español, sin depender de `dateparser`.

**Por qué:** el formato de Todo Jujuy (`"8 de mayo de 2025 - 12:16"`) es estable y
conocido. La regex es determinística, sin ambigüedad de locale y sin overhead de carga
de `dateparser`. El diccionario de meses es trivial (12 entradas).

**Alternativa descartada:** `dateparser.parse(text, languages=['es'])` — funciona pero
añade dependencia implícita de `dateparser` al scraper y es menos predecible para fechas
con hora adjunta.

### D2: Verificar `repo.existe(url)` solo con la URL del listado, antes del GET

**Decisión:** en el loop de listado, para cada URL detectada, llamar `repo.existe(url)`
antes de hacer `_get(url)`. Si ya existe, `continue`.

**Por qué:** REQ-SCR-02 — "BEFORE hacer GET al artículo completo, the system SHALL
verificar si la URL ya existe". Esto evita requests innecesarios en re-runs.

**Consecuencia:** `scrape()` recibe `repo: NoticiaRepository` como argumento en el
constructor (inyección), no como parámetro de `scrape()`. Esto mantiene la firma
`scrape() -> Iterator[RawArticle]` que el runner espera.

### D3: Stop de paginación cuando fecha < FECHA_LIMITE

**Decisión:** extraer la fecha del primer artículo de la página. Si `fecha < fecha_limite`,
detener la paginación (`break`). No continuar con artículos anteriores.

**Por qué:** REQ-SCR-01 — "the system SHALL recorrer ... UNTIL encontrar un artículo con
`fecha < fecha_limite`". Asumimos que el listado está ordenado cronológicamente
descendente (más reciente primero), lo que es el comportamiento estándar de los CMS.

**Riesgo:** si una página mezcla fechas no ordenadas, el stop puede ser prematuro.
Mitigación documentada en `tasks.md` (verificar en fixture que el listado es cronológico).

### D4: Filtro de párrafos boilerplate por substring

**Decisión:** filtrar párrafos cuyo texto contenga `"Copyright"` o `"Sumate al Canal"`.
El filtro es case-sensitive y por `in` (no regex).

**Por qué:** los dos boilerplates documentados en `crashscraper-patterns.md` son strings
fijos. Substring `in` es O(n) y suficiente; una regex sería over-engineering.

**Alternativa descartada:** filtrar por longitud mínima de párrafo — descartado porque
eliminaría párrafos legítimamente cortos (nombres de víctimas, fechas de sucesos).

### D5: `contenido_crudo` = HTML completo de `div.col-12.col-lg-8`

**Decisión:** `contenido_crudo = str(content_div)` donde `content_div` es el primer
`div` con clases `col-12` y `col-lg-8`. `contenido` = texto limpio de los párrafos
filtrados.

**Por qué:** `RawArticle` requiere ambos campos. El HTML crudo permite reprocesar sin
re-scrapear (útil para F3/F4 si los patrones de extracción cambian).

### D6: Fixture `articulo.html` construido a mano (no capturado online)

**Decisión:** crear `tests/fixtures/html/todojujuy/articulo.html` como HTML mínimo
representativo con la estructura CSS documentada, en lugar de capturar un artículo real.

**Por qué:** capturar HTML real requiere conexión online en el momento de escribir el
test, introduce datos de personas reales en el repo y hace el test frágil ante cambios
del sitio. Un fixture mínimo pero estructuralmente correcto es suficiente para testear el
parser y es completamente determinístico.

**Consideración ética:** dado que el proyecto trabaja con datos de víctimas de femicidio,
no se incluyen nombres reales ni datos identificatorios en los fixtures de test — solo
datos ficticios que repliquen la estructura HTML.

## Risks / Trade-offs

- **[Riesgo] La estructura HTML de Todo Jujuy puede haber cambiado** desde el snapshot de
  2026-04-19. Mitigación: el test unitario usa el fixture local (no hace GET real), así que
  el test pasa siempre; si el scraper falla en producción, se detecta al correr
  `validate-sources` nuevamente.

- **[Riesgo] La paginación puede tener un límite no documentado** (ej. max 50 páginas).
  Mitigación: el loop tiene una guarda `MAX_PAGINAS = 200` como safety para evitar loops
  infinitos por bug.

- **[Trade-off] `repo` en constructor acopla el scraper al repository** — el test de
  integración necesita pasar un repo real; el test unitario usa un `repo` mock con
  `existe()` retornando `False`. Esto es coherente con el diseño general de
  `add-core-infrastructure` (inyección por constructor).

## Migration Plan

1. `docker compose up -d postgres` + `uv run alembic upgrade head` (ya hecho en `add-core-infrastructure`)
2. Crear `femiscraper/scrapers/todojujuy.py`
3. Crear fixtures + tests
4. `uv run pytest tests/scrapers/test_todojujuy.py -v`
5. `uv run ruff check femiscraper/scrapers/todojujuy.py tests/scrapers/test_todojujuy.py`

## Open Questions

_(ninguna — el patrón HTML está documentado y validado)_
