# Validación de fuentes — femiscraper

**Fecha:** 2026-04-19  
**Timestamp:** 2026-04-19T14:43:30.161975+00:00  
**User-Agent:** `Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36`  
**requests:** 2.33.1 · **beautifulsoup4:** 4.14.3

## Matriz de resultados

| Medio | ID fuente | URL probada | HTTP | size_bytes | elapsed_ms | patron_aplica | sel_matches | recomendación |
|---|---|---|---|---|---|---|---|---|
| El Tribuno Jujuy | `eltribuno` | https://www.eltribuno.com/jujuy/policiales | 200 | 183881 | 792 | probable ✅ | 17 | usar patrón crashscraper |
| Portal del Norte | `portaldelnorte` | https://portaldelnorte.com/category/policiales | 200 | 229397 | 450 | n/a - reimplementar | n/a | reimplementar desde cero (sin referencia previa) |
| El Submarino | `elsubmarino` | https://elsubmarinojujuy.com.ar/tag/policial/ | 200 | 73777 | 400 | probable ✅ | 2 | usar patrón crashscraper |
| Somos Jujuy | `somosjujuy` | https://www.somosjujuy.com.ar/policiales/ | 200 | 38102 | 441 | probable ✅ | 39 | usar patrón crashscraper |
| Jujuy al Momento | `jujuyalmomento` | https://www.jujuyalmomento.com/contenidos/policiales.html | 200 | 96468 | 206 | probable ✅ | 125 | usar patrón crashscraper |
| Pregón | `pregon` | https://www.pregon.com.ar/Policial | 200 | 58929 | 380 | probable ✅ | 5 | usar patrón crashscraper |
| Jujuy Noticias | `jujuynoticias` | https://jujuynoticias.com.ar/category/policiales | 200 | 67783 | 2423 | n/a - reimplementar | n/a | reimplementar desde cero (sin referencia previa) |
| Todo Jujuy | `todojujuy` | https://www.todojujuy.com/policiales | 200 | 100982 | 255 | probable ✅ | 43 | usar patrón crashscraper |
| Qué Pasa Jujuy | `quepasajujuy` | https://www.quepasajujuy.com.ar/category/policiales | 200 | 224856 | 467 | n/a - reimplementar | n/a | reimplementar desde cero (sin referencia previa) |
| Jujuy al Día | `jujuyaldia` | https://www.jujuyaldia.com.ar/category/policiales | 200 | 725475 | 667 | n/a - reimplementar | n/a | reimplementar desde cero (sin referencia previa) |

## Resumen

- **OK (2xx):** 10/10
- **Con divergencia de patrón:** 0
- **Caídos / sin respuesta:** 0

## Notas por medio

### ✅ El Tribuno Jujuy (`eltribuno`)

- HTTP: 200
- Tamaño: 183,881 bytes
- Tiempo: 792 ms
- Patrón aplica: probable ✅
- Selector usado: `article, .article-item`
- Matches: 17
- Snapshot: `tests/fixtures/html/eltribuno/listado.html`

### ⚠️ Portal del Norte (`portaldelnorte`)

- HTTP: 200
- Tamaño: 229,397 bytes
- Tiempo: 450 ms
- Patrón aplica: n/a - reimplementar
- Selector usado: `N/A`
- Matches: n/a
- Snapshot: `tests/fixtures/html/portaldelnorte/listado.html`
- **Pista para scraper:** Selector candidato: `div.mvp-post-add-story a`. URLs WordPress `https://portaldelnorte.com/[slug]/`. Sin JSON-LD. Sin paginación visible en snapshot (posiblemente AJAX).

### ✅ El Submarino (`elsubmarino`)

- HTTP: 200
- Tamaño: 73,777 bytes
- Tiempo: 400 ms
- Patrón aplica: probable ✅
- Selector usado: `div.post-listing article.item-list`
- Matches: 2
- Snapshot: `tests/fixtures/html/elsubmarino/listado.html`

### ✅ Somos Jujuy (`somosjujuy`)

- HTTP: 200
- Tamaño: 38,102 bytes
- Tiempo: 441 ms
- Patrón aplica: probable ✅
- Selector usado: `a[href*='/policiales/']`
- Matches: 39
- Snapshot: `tests/fixtures/html/somosjujuy/listado.html`

### ✅ Jujuy al Momento (`jujuyalmomento`)

- HTTP: 200
- Tamaño: 96,468 bytes
- Tiempo: 206 ms
- Patrón aplica: probable ✅
- Selector usado: `a[href*='-n']`
- Matches: 125
- Snapshot: `tests/fixtures/html/jujuyalmomento/listado.html`

### ✅ Pregón (`pregon`)

- HTTP: 200
- Tamaño: 58,929 bytes
- Tiempo: 380 ms
- Patrón aplica: probable ✅
- Selector usado: `h4.titulo`
- Matches: 5
- Snapshot: `tests/fixtures/html/pregon/listado.html`

### ⚠️ Jujuy Noticias (`jujuynoticias`)

- HTTP: 200
- Tamaño: 67,783 bytes
- Tiempo: 2423 ms
- Patrón aplica: n/a - reimplementar
- Selector usado: `N/A`
- Matches: n/a
- Snapshot: `tests/fixtures/html/jujuynoticias/listado.html`
- **Pista para scraper:** Selector: `a.vw-post-box__link` dentro de `div.vw-post-box` (9 artículos por página). URLs con fecha: `https://www.jujuynoticias.com.ar/YYYY/MM/DD/[slug]/`. CollectionPage JSON-LD pero sin artículos. Paginación puede ser AJAX.

### ✅ Todo Jujuy (`todojujuy`)

- HTTP: 200
- Tamaño: 100,982 bytes
- Tiempo: 255 ms
- Patrón aplica: probable ✅
- Selector usado: `a[href*='n']`
- Matches: 43
- Snapshot: `tests/fixtures/html/todojujuy/listado.html`

### ⚠️ Qué Pasa Jujuy (`quepasajujuy`)

- HTTP: 200
- Tamaño: 224,856 bytes
- Tiempo: 467 ms
- Patrón aplica: n/a - reimplementar
- Selector usado: `N/A`
- Matches: n/a
- Snapshot: `tests/fixtures/html/quepasajujuy/listado.html`
- **Pista para scraper:** Selector: `article.item.news.withlink` (5 artículos). URLs relativas `/policiales/[slug]/`. WebPage JSON-LD de sección. Sin paginación visible en snapshot.

### ⚠️ Jujuy al Día (`jujuyaldia`)

- HTTP: 200
- Tamaño: 725,475 bytes
- Tiempo: 667 ms
- Patrón aplica: n/a - reimplementar
- Selector usado: `N/A`
- Matches: n/a
- Snapshot: `tests/fixtures/html/jujuyaldia/listado.html`
- **Pista para scraper:** Selector: `article.l-post.small-post` (6 artículos). URLs WordPress con fecha: `https://www.jujuyaldia.com.ar/YYYY/MM/DD/[slug]/`. Paginación estándar WP (`/page/N/`). ⚠️ Requiere User-Agent browser (REQ-SCR-04). JSON-LD wrapper vacío — parsear HTML directamente.
