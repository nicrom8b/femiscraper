# Sondeo de profundidad temporal hasta 2020 — 2026-05-17

Pregunta de partida: **¿podemos extender la cobertura de todos los scrapers
hasta el año 2020?** En caso negativo, **¿en cuáles tendríamos problemas?**

Este documento complementa [sondeo-historico-2026-05-16.md](./sondeo-historico-2026-05-16.md)
que cubría el sondeo del histórico desde 2026-01-01.

---

## TL;DR

- **5 de 10 medios** pueden técnicamente cubrir desde 2020.
- **5 medios** están limitados a artículos recientes por restricción del
  propio medio (no del scraper).
- La división no es por "calidad del scraper", sino por **qué expone
  públicamente cada sitio**.

---

## Resultado real del backfill (2026-10-21)

El backfill se ejecutó con meta **2021-01-01** (no 2020) y ventana
`scrape --desde 2021-01-01`. El corpus pasó de **5.247 a 19.651 noticias**
(+14.404). Lo alcanzado por fuente:

| Medio | Alcanzado | Techo real / motivo |
|---|---|---|
| `somosjujuy` | **2021-01-01** | 2018-02 (sub-sitemaps); se cortó en la meta |
| `jujuyaldia` | **2021-01-01** | 2010-12 (WP API); se cortó en la meta |
| `todojujuy` | **2021-01-01** | 2012-01 (sub-sitemaps); se cortó en la meta |
| `elsubmarino` | **2021-01-03** | 2018 (tags); se cortó en la meta |
| `jujuynoticias` | **2021-10-29** | el sitio no archiva antes de esa fecha |
| `pregon` | 2025-06-01 | el AJAX se estanca y luego responde HTTP 400 |
| `portaldelnorte` | 2023-08-23 | el medio no expone notas anteriores |
| `eltribuno` | 2026-03-09 | solo frontend reciente |
| `jujuyalmomento` | 2026-05-06 | solo frontend reciente |
| `quepasajujuy` | 2026-05-02 | solo frontend reciente |

Notas de implementación:

- `somosjujuy` y `todojujuy` requirieron el modo de descubrimiento por
  sub-sitemap mensual (no existía).
- `jujuyaldia` funcionó con `requests` a pesar del 403 de Cloudflare a `curl`
  (el WAF distingue por stack del cliente).
- `pregon` necesitó que la corrida no cortara por "página conocida" y que el
  AJAX fallara de forma graceful.
- Los 5.247 registros previos ya estaban clasificados; las 14.404 nuevas
  pasaron por `classify` y `embed`, y la capa 2 quedó sin pendientes.
- Detalle operativo y decisiones: `openspec/changes/backfill-historico/`.

---

## ✅ Medios que SÍ pueden llegar a 2020

| Medio | Vía técnica | Profundidad confirmada | Esfuerzo |
|---|---|---|---|
| **jujuyaldia** | WP REST API `categories=6` | **2010-12-12** (13,939 artículos en cat Policiales) | **Bajo** — ya implementado en WP API. Solo bajar `FECHA_LIMITE` |
| **elsubmarino** | Paginación de `/tag/femicidio/` (y otras) | **2018** (40+ páginas en /tag/femicidio/) | **Bajo** — solo bajar `FECHA_LIMITE` |
| **pregon** | API AJAX interna `CalledConsultasExternas.php` (section=91) | Confirmado **2024-12** en 11 batches × 100. Llegaría a 2020 con ~40-50 batches | **Bajo** — ya implementado, solo bajar `FECHA_LIMITE` |
| **somosjujuy** | Sub-sitemaps mensuales (`sitemapNoticias<YYYYMM>.xml`) | **2018-02** confirmado. 96 URLs/mes en cat policiales en enero 2020 | **Medio** — requiere implementar lector de sub-sitemaps |
| **todojujuy** | Sitemap index `/sitemap/news-full/sitemap-index.xml` con 168 sub-sitemaps mensuales `.xml.gz` | **2012-01** disponible. 14 años de archivo | **Medio** — requiere implementar lector de `.xml.gz` |

### Detalle por medio

#### jujuyaldia — el más fácil

```bash
# Verificación
curl -s 'https://www.jujuyaldia.com.ar/wp-json/wp/v2/posts?categories=6&per_page=1&orderby=date&order=asc&_fields=date,link' --insecure
# → más viejo: 2010-12-12
# → X-WP-Total: 13939
```

Para extender: bajar `FECHA_LIMITE` en `.env`. El scraper actual ya pagina
correctamente la WP API.

#### elsubmarino — fácil

Paginación de tags ya funciona. Solo `FECHA_LIMITE`. Verificación:

```
/tag/femicidio/page/30/ → último artículo: 2020-10-13
/tag/femicidio/page/40/ → último artículo: 2018-11-21
```

#### pregon — fácil con paciencia

API AJAX interna acepta `quantity=100` con `ContentsExist` acumulado.
Cada call retrocede ~1-2 meses. Para llegar a 2020 son ~40-50 calls
(~10-15 minutos con `delay_pagina=3s`).

Hay un detalle a tener en cuenta: durante el sondeo, después de ~11 calls
el server respondió con error de formato (probable rate limit transitorio).
Habría que agregar reintento exponencial al loop AJAX.

#### somosjujuy — medio esfuerzo

**Hallazgo clave:** `https://www.somosjujuy.com.ar/sitemap.xml` es un
**índice** con 100 sub-sitemaps mensuales:

```
sitemapNoticias201802.xml  (185 KB, 1022 URLs, 96 en /policiales/)
sitemapNoticias201803.xml
...
sitemapNoticias202601.xml
```

Implementación necesaria: scraper que:
1. Lea el índice principal
2. Para cada sub-sitemap dentro del rango `[FECHA_LIMITE, hoy]`, descargue
   el XML
3. Filtre URLs que contengan `/policiales/`
4. Fetchee cada artículo individualmente (o use info del sitemap si trae fecha)

#### todojujuy — medio esfuerzo (gzip)

`https://www.todojujuy.com/sitemap/news-full/sitemap-index.xml` lista
**168 sub-sitemaps** desde **2012-01** hasta **2026-05**. Formato:
`sitemap-YYYYMM.xml.gz` (comprimido).

Implementación: similar a somosjujuy, pero con `gzip.decompress()` de la
respuesta.

---

## ❌ Medios que NO pueden llegar a 2020

| Medio | Razón | Cobertura técnica disponible |
|---|---|---|
| **portaldelnorte** | WP API `categories=28 (policiales)` solo tiene **126 posts totales**. El más viejo es **2023-08-23**. | Hasta agosto 2023 |
| **eltribuno** | Frontend expone solo **5 páginas reales** (~70 arts). A partir de página 6 el sitio repite la página 1. No hay sitemap útil ni API. Wayback: timeout en CDX. | Desde marzo 2026 únicamente |
| **jujuyalmomento** | `?page=N` no funciona — todas las páginas devuelven los mismos 32 artículos. Sin AJAX, sin paginación, sin API. Sitemap principal: 22 URLs (no útil). Wayback: solo 2 snapshots de policiales en 2026 (feb-13, mar-28). | Solo últimos ~30 artículos |
| **quepasajujuy** | Sin paginación funcional (`/page/N/` da 404, `?paged/page/offset` redirigen). Sin WP API. Sin sitemap. Wayback: timeout. | Solo últimos ~60 artículos |
| **jujuynoticias** | Sitio caído (DNS no resuelve `www.jujuynoticias.com.ar`). Cuando vuelva, ver. | Indeterminado |

### Detalle por medio

#### portaldelnorte

```bash
curl -s 'https://portaldelnortejujuy.com.ar/wp-json/wp/v2/posts?categories=28&per_page=1&orderby=date&order=asc&_fields=date,link' --insecure
# → más viejo: 2023-08-23
# → X-WP-Total: 126
```

El sitio es pequeño y la categoría policiales solo tiene 126 posts totales.
**No hay forma técnica de obtener artículos previos a agosto 2023.**

#### eltribuno

Ya analizado en `sondeo-historico-2026-05-16.md`:

- Pages 1-5: contenido único (~70 arts desde 2026-03-31)
- Pages 6-200: bucle del contenido de la página 1
- Sin sitemap dedicado, sin API
- Wayback CDX da timeout repetido

**Única vía teórica:** Wayback Machine con queries iterativos por snapshot.
Esfuerzo alto, beneficio incierto.

#### jujuyalmomento

Verificado:
- p1, p2, p5, p10, p15, p20, p24: **mismos 32 links exactos**
- Sin AJAX, sin botón "cargar más"
- Sin sitemap específico de policiales
- Wayback: 2 snapshots de listado en 2026

**Sin forma técnica práctica para histórico.**

#### quepasajujuy

Verificado:
- `/page/N/`: 404
- `?paged=N`: 301 redirect
- `?offset/start`: 301 redirect
- WP REST API: 404 (no es WordPress)
- No hay links de paginación en HTML
- Wayback CDX: timeout sostenido

**Sin forma técnica práctica para histórico.**

#### jujuynoticias

Sitio caído al momento de este sondeo. Acción: re-verificar cuando el
sitio vuelva a responder. Si vuelve, probable que tenga WP API navegable
(es el medio que ya la usa el scraper actual).

---

## Cobertura proyectada con FECHA_LIMITE=2020-01-01

Si bajamos `FECHA_LIMITE` a 2020-01-01 y los 5 medios "OK" funcionan a
pleno:

| Medio | Artículos estimados | Notas |
|---|---:|---|
| **jujuyaldia** | ~10,000+ | Cat policiales tiene 13,939 totales; ~10k podrían ser de 2020-en-adelante |
| **somosjujuy** | ~5,000+ | ~96 arts/mes × 72 meses (2020-01 → 2026-05) |
| **todojujuy** | ~10,000+ | 168 meses de sitemap, ~60 meses serían 2020+; volumen alto |
| **pregon** | ~5,000+ | API AJAX, ~100/batch × 50 batches a paginar |
| **elsubmarino** | ~400 | tags femicidio + violencia, ~10-15 arts/mes en ese tema |
| **portaldelnorte** | 126 | máximo disponible (todos los posts en cat 28) |
| **eltribuno** | ~70 | solo lo del frontend actual |
| **jujuyalmomento** | ~30 | solo los últimos del listado |
| **quepasajujuy** | ~60 | solo lo accesible del listado |
| **jujuynoticias** | ? | depende de cuándo vuelva el sitio |
| **TOTAL** | **~30,000+** | versus 1,558 actuales |

---

## Plan de implementación sugerido

### Fase A — Quick wins (sin código nuevo, solo `.env`)

1. Bajar `FECHA_LIMITE` a 2020-01-01
2. Re-correr **jujuyaldia, elsubmarino, pregon**
3. Verificar: ~15,000 nuevos artículos

Tiempo estimado: 1-2 horas de scraping concurrente.

### Fase B — Sitemap-based scrapers

4. Implementar **somosjujuy** vía sub-sitemaps mensuales
5. Implementar **todojujuy** vía sitemap-index + `.xml.gz`

Tiempo estimado: 1 día de desarrollo (2 nuevos modos + tests).

### Fase C — Aceptar limitaciones

6. Documentar que **portaldelnorte, eltribuno, jujuyalmomento, quepasajujuy**
   solo tienen cobertura reciente por restricción del medio.
7. Si vuelve **jujuynoticias**, re-evaluar.

### Fase opcional D — Wayback Machine

Para los 4 medios limitados, parsear snapshots de Wayback. Esfuerzo
alto, retorno marginal (~50-200 artículos extra por medio).

---

## Comandos útiles para retomar

```bash
# 1. Verificar profundidad de un medio vía WP API
curl -s 'https://<dominio>/wp-json/wp/v2/posts?categories=<id>&per_page=1&orderby=date&order=asc&_fields=date' --insecure

# 2. Listar sub-sitemaps de somosjujuy
curl -s 'https://www.somosjujuy.com.ar/sitemap.xml' --insecure | grep -o '<loc>[^<]*</loc>'

# 3. Listar sub-sitemaps de todojujuy
curl -s 'https://www.todojujuy.com/sitemap/news-full/sitemap-index.xml' --insecure | grep -o '<loc>[^<]*</loc>'

# 4. Descargar y descomprimir un sub-sitemap de todojujuy
curl -s 'https://www.todojujuy.com/sitemap/news-full/sitemap-202001.xml.gz' --insecure | gunzip | head

# 5. Una vez ajustado FECHA_LIMITE en .env, correr scraper específico:
uv run python -m femiscraper.main scrape --fuente jujuyaldia
```
