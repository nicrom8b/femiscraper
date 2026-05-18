# Sondeo de histórico y arreglos de scrapers — 2026-05-16

Investigación realizada para responder: **¿podemos garantizar cobertura desde
2026-01-01 en los 10 medios?** y, en caso negativo, **qué vías alternativas
existen para conseguir histórico más profundo**.

---

## 1. Arreglos aplicados hoy

Se descubrieron varios bugs y desactualizaciones durante el intento de
poblar todos los medios desde `2026-01-01`. Tabla resumen:

| Medio | Problema | Fix |
|---|---|---|
| **elsubmarino** | Scrapeaba `/tag/policial/` (abandonada, último artículo 2019). Las noticias relevantes están en `/tag/femicidio/` y `/tag/violencia-de-genero/`. | `BASE_URL` → template `tag/{tag}/` + lista `TAGS = ["femicidio", "violencia-de-genero"]`. Deduplicación por URL entre tags. |
| **portaldelnorte** | Apuntaba a `portaldelnorte.com` (sitio uruguayo). Estructura HTML MVP no aplica al sitio real. | `BASE_URL` → `portaldelnortejujuy.com.ar`. Scraper reescrito: extrae fecha de URL (`/YYYY/MM/DD/slug/`), usa `article` tags y `div.entry-content`. **6 artículos uruguayos borrados de la DB.** |
| **jujuyaldia** | (a) Selector `article.l-post.small-post` solo capturaba 6 de 16 artículos por página. (b) Frontend solo expone 1394 páginas con paginación lenta. | (a) Selector → `article.l-post` (16/16). (b) Reescrito para usar **WP REST API** filtrada por categoría `Policiales` (id=6) — 2 requests para los 186 artículos disponibles desde 2026-01-01, contenido incluido. |
| **eltribuno** | (a) `scrape()` no aceptaba `repo` → refetcheaba duplicados; (b) Paginación cíclica: a partir de la página 6 el sitio repite contenido de la página 1, scraper iba hasta `MAX_PAGINAS=200`. | (a) Agregado `repo` y `repo.existe()`. (b) Set `processed` en memoria + early-return cuando una página entera ya fue vista. |
| **pregon** | (a) El selector del API AJAX (`h4.titulo`) ya no aplicaba — el HTML de respuesta migró a `<article>` con otras clases. El scraper paraba en el primer batch. (b) `quantity=10` requería muchas requests. | (a) Fallback con regex `_RE_NOTA` que captura `/nota/<id>/YYYY/MM/<slug>` regardless del wrapper. (b) `quantity=100` para minimizar requests y llegar al histórico. |

**Estado del scraping tras los fixes (al 2026-05-17, 00:00):**

| Fuente | Total | Desde | Hasta |
|---|---:|---|---|
| todojujuy | 595 | 2025-01-16 | 2026-05-16 |
| somosjujuy | 337 | 2026-02-02 | 2026-05-16 |
| jujuyaldia | 193 | 2026-01-01 | 2026-05-16 |
| pregon | 167 | 2026-01-02 | 2026-05-15 |
| eltribuno | 77 | 2026-03-31 | 2026-05-16 |
| jujuyalmomento | 64 | 2026-05-06 | 2026-05-15 |
| quepasajujuy | 63 | 2026-05-02 | 2026-05-16 |
| elsubmarino | 32 | 2026-01-04 | 2026-05-15 |
| portaldelnorte | 17 | 2026-01-05 | 2026-05-14 |
| jujuynoticias | 13 | 2025-01-24 | 2026-03-26 |

**Total ~1558 artículos.** `FECHA_LIMITE=2026-01-01` en `.env`.

---

## 2. Cobertura real desde 2026-01-01

Solo 2 de 10 medios tienen cobertura completa desde enero 2026:
**todojujuy y elsubmarino**. El resto tiene gaps importantes:

- **somosjujuy**: arranca recién en feb 2026 (paginación frontend no llega antes)
- **jujuyalmomento, quepasajujuy, pregon, eltribuno**: solo últimas semanas/meses
- **portaldelnorte, jujuyaldia**: cobertura parcial post-fixes de hoy (faltó terminar el run)
- **jujuynoticias**: cubre 2025 pero el último artículo es de marzo 2026 (el medio bajó la frecuencia)

**Causa raíz común:** los frontends de las secciones policiales de la mayoría
de estos medios solo exponen las últimas N páginas (o repiten contenido en
páginas altas, como El Tribuno). El archivo histórico existe en el backend
pero no es navegable desde el frontend público.

---

## 3. Sondeo de vías alternativas para histórico

Se probó qué expone cada medio en endpoints estándar de WordPress / SEO:

| Medio | sitemap.xml | RSS feed | WP REST API | Wayback CDX |
|---|---|---|---|---|
| eltribuno | 0KB | 19KB ✅ | ❌ 404 | timeout |
| somosjujuy | 12KB ✅ | ❌ 404 | ❌ 404 | **100k+ URLs ✅✅** |
| jujuyalmomento | 11KB ✅ | ❌ 404 | ❌ 404 | timeout |
| elsubmarino | 13KB ✅ | 17KB ✅ | **200 ✅** | 0 |
| pregon | **1.9 MB ✅✅** | ❌ 404 | ❌ 404 | timeout |
| todojujuy | 8KB ✅ | ❌ 404 | ❌ 404 | 0 |
| portaldelnorte | 1KB | 48KB ✅ | **200 ✅** | 2889 ✅ |
| jujuynoticias | 4KB ✅ | 70KB ✅ | **200 ✅** *(ya usa)* | 3041 ✅ |
| quepasajujuy | ❌ 404 | ❌ 404 | ❌ 404 | timeout |
| jujuyaldia | ❌ ERR | 25KB ✅ | **200 ✅** | timeout |

**Notas:**
- Wayback errores marcados como "timeout" fueron de la API CDX (`web.archive.org/cdx/search/cdx`), no del sitio. Reintento individual puede dar resultados.
- Los sitemaps de 8–13 KB son típicamente **sitemap indexes**: apuntan a sitemaps de artículos más grandes. Hay que seguir el índice.
- Wayback "0" en elsubmarino y todojujuy probablemente sea por que el query devolvió pocas URLs con `collapse=urlkey` y `statuscode:200`. El portal real puede tener snapshots.

### Hallazgos clave

1. **pregon: sitemap.xml de 1.9 MB**. Casi con certeza lista todos los
   artículos del sitio (no solo policiales). Filtrar por sección y fecha
   debería dar un histórico muy completo. Vía más prometedora del grupo.

2. **WordPress REST API disponible** en `elsubmarino`, `jujuyaldia`,
   `portaldelnorte` (y `jujuynoticias`, ya usado). Permite paginación
   arbitraria (`?per_page=100&page=N`) sin las limitaciones del frontend.
   Para policiales: filtrar por categoría o tag vía API.

3. **somosjujuy en Wayback Machine** tiene **>100k URLs** archivadas. Si
   los snapshots están bien (HTML completo, no solo la home), es la vía
   para extraer histórico ahí.

4. **quepasajujuy** es el más cerrado: sin sitemap, sin RSS, sin API. Solo
   queda paginación frontend o Wayback (no probado completamente).

---

## 4. Limitaciones conocidas

- **El Tribuno**: el sitio no expone más de 5 páginas reales (~70 artículos
  desde ~2026-03-31). El histórico anterior no es alcanzable por
  paginación. Wayback es la única opción.

- **Sitios con cert auto-firmado** (elsubmarino, portaldelnorte, eltribuno,
  jujuyaldia): se usa `verify=False`. No es problema funcional pero genera
  warnings.

- **delay_articulo=2.0s** + **delay_pagina=3.0s** + **retries [5,15,45]**: 
  scrapers con paginación profunda pueden tardar mucho. jujuyaldia tiene
  1394 páginas indexadas en su frontend.

---

## 5. Resultados de profundización (post-sondeo)

Después del sondeo inicial se exploraron las dos vías más prometedoras:

### Pregón vía sitemap → desestimado, pero API AJAX arreglado

El sitemap.xml (1.9 MB, 12,397 URLs) no segrega por sección — todos los
`/nota/` van mezclados. Filtrar por policiales requeriría visitar cada
artículo: 12k requests × 2s ≈ 7 horas. Inviable.

**En su lugar** se descubrió que el endpoint AJAX interno
`CalledConsultasExternas.php` ya filtra por `section=91` (Policial).
El scraper existente estaba roto por un cambio en el HTML de la respuesta
(de `h4.titulo` a `<article>`). Una vez arreglado y subido `quantity` a
100, recuperó **157 artículos nuevos** cubriendo todo 2026.

### WP REST API → solo jujuyaldia aprovecha

| Sitio | WP API útil | Razón |
|---|---|---|
| **jujuyaldia** | ✅ Sí | Categoría `Policiales` (id=6) con 186 posts desde 2026-01-01. 2 requests vs paginar 1394 páginas del frontend. |
| portaldelnorte | ❌ No mejora | Cat `policiales` (id=28) expone 17 posts desde 2026-01-01 — exactamente lo mismo que el frontend. |
| elsubmarino | ❌ No mejora | Sin categoría unificada; las tags relevantes (femicidio, violencia-de-genero) que ya usa el scraper son las correctas. |

**Lección:** la WP API no expone más que el frontend cuando el sitio ya
publica todos los artículos en su sección pública. El cuello de botella en
varios medios no es el scraper, es lo que cada medio publica/archiva.

---

## 6. Próximos pasos sugeridos (actualizado)

### Lo que **queda por intentar** (en orden de probable rentabilidad)

1. **somosjujuy vía Wayback Machine** — confirmado 100k+ URLs archivadas.
   Si los snapshots son HTML completos (no solo metadatos), recuperaríamos
   histórico previo a feb 2026 (donde el frontend hoy se planta).

2. **todojujuy vía sitemap (probable index)** — sitemap.xml de 8KB es chico,
   típicamente apunta a sitemaps de artículos paginados. Aunque todojujuy
   ya tiene 595 artículos desde ene 2025, el sitemap podría dar fechas más
   antiguas o llenar gaps.

3. **jujuyalmomento vía sitemap (index)** — sitemap.xml de 11KB. Solo
   tenemos artículos desde 2026-05-06. Sondear si hay más histórico.

### Lo que **probablemente no rinde**

- **eltribuno**: confirmed el sitio solo tiene 5 páginas reales. Wayback
  sería la única opción y eltribuno dio timeout en CDX (reintentable).
- **quepasajujuy**: sin sitemap, sin RSS, sin API. Frontend → 63 artículos.
- **jujuynoticias**: el medio bajó la frecuencia de publicación; último
  artículo de mar 2026.
- **portaldelnorte, elsubmarino**: ya confirmados — frontend = API en
  cobertura de policiales.

### Cobertura actual desde 2026-01-01 (medios con histórico real)

| Cobertura | Medios |
|---|---|
| ✅ Completa (ene → hoy) | todojujuy, jujuyaldia, pregon, elsubmarino, portaldelnorte |
| Parcial | somosjujuy (desde feb), eltribuno (desde marzo) |
| Limitada (solo mayo) | jujuyalmomento, quepasajujuy |
| Estancada | jujuynoticias (último: marzo) |

---

## 6. Comandos útiles para retomar

```bash
# Estado actual de la DB
docker compose exec postgres psql -U femiscraper -d femiscraper -c "
  SELECT fuente, COUNT(*) AS total, MIN(fecha)::date AS oldest, MAX(fecha)::date AS newest
  FROM noticias GROUP BY fuente ORDER BY total DESC;
"

# Wayback CDX para un dominio (filtra por path):
curl -s 'https://web.archive.org/cdx/search/cdx?url=DOMINIO/PATH/*&output=json&from=20250101&to=20261231&filter=statuscode:200&collapse=urlkey&limit=5000' --insecure

# Ver sitemap de pregon
curl -s 'https://www.pregon.com.ar/sitemap.xml' --insecure | head -100

# WP REST API (ejemplo elsubmarino)
curl -s 'https://elsubmarinojujuy.com.ar/wp-json/wp/v2/posts?per_page=10&page=1' --insecure | jq '.[].link'

# Listar categorías para WP API (para filtrar por policiales)
curl -s 'https://elsubmarinojujuy.com.ar/wp-json/wp/v2/categories?per_page=100' --insecure | jq '.[] | {id, name, slug}'
```
