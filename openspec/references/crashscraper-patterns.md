# Referencia: Patrones CrashScraper

**Tipo:** referencia — no implementar, solo leer
**Fuente:** `~/unju/crashscraper/app/scrapers/`
**Propósito:** documentar patrones HTML probados y funcionando para cada medio.
**Último relevamiento de CrashScraper:** 2026-04-18

> [!warning] Los patrones aquí documentados son TENTATIVOS
> CrashScraper fue construido en un momento anterior a femiscraper. Los dominios, rutas de sección, estructura de paginación y marcado HTML pueden haber cambiado desde entonces.
>
> **Antes de implementar cualquier scraper** ejecutar el change `validate-sources` (ver `GUIA-IMPLEMENTACION.md`): hacer GET manual a cada URL listada, verificar HTTP 200, confirmar que los selectores (`article`, `h2`, clases CSS) siguen coincidiendo, y registrar divergencias en un cuadro de validación.
>
> Si un patrón de esta referencia no coincide con el HTML actual, **actualizar el scraper con el patrón real observado**, y anotar aquí la divergencia con fecha. No asumir que este documento refleja la realidad del sitio hoy.

> [!important] Diferencias arquitectónicas con femiscraper
> CrashScraper NO es la base de femiscraper — la arquitectura es distinta.
> Lo que se hereda: el conocimiento de la estructura HTML de cada diario.
>
> | Aspecto | CrashScraper | femiscraper |
> |---|---|---|
> | `scrape()` firma | `scrape(db) -> int` | `scrape() -> Iterator[RawArticle]` (generator) |
> | Persistencia | directa en `scrape()` | delegada a `NoticiaRepository` |
> | Sección scrapeada | variada (tags, secciones de accidentes) | **policiales para todos** |
> | Dedup | por URL en el momento de guardar | `repo.existe(url)` antes de hacer GET |
> | Rate limit | `time.sleep()` hardcodeado | `DELAY_ARTICULO` / `DELAY_PAGINA` desde config |

---

## Patrones por medio

### El Tribuno Jujuy

**URL crashscraper:** `https://eltribunodejujuy.com/seccion/policiales`
**URL femiscraper:** `https://www.eltribuno.com/jujuy/policiales` ⚠️ verificar si es el mismo dominio

**Paginación:** numérica en la URL — `/seccion/policiales/2`, `/seccion/policiales/3`

**Fecha:** extraída de la URL del artículo, no del HTML
```python
# URL ejemplo: .../2025-1-29-0-31-0-titulo-de-la-noticia
date_parts = url.split('/')[-1].split('-')[:3]
article_date = datetime.date(int(date_parts[0]), int(date_parts[1]), int(date_parts[2]))
```

**Links:** `soup.find_all('article')` o `soup.find_all(class_='article-item')` → `item.find('a')['href']`

**Título:** `item.find('h2') or item.find('h3') or item.find(class_='title')`

**Contenido del artículo:**
```python
article = soup.find('article')
raw_html = str(article)
paragraphs = article.find_all('p')
clean_text = "\n\n".join([p.get_text().strip() for p in paragraphs])
```

**Gotchas:**
- La fecha está en la URL del artículo, no en la página de listado ni en el HTML del artículo
- Parar cuando `article_date < FECHA_LIMITE`

---

### Somos Jujuy

**URL crashscraper:** `https://www.somosjujuy.com.ar/policiales/`
**URL femiscraper:** `https://somosjujuy.com/category/policiales` ⚠️ verificar dominio exacto

**Paginación:** `?page=N` — detectar fin por contenido duplicado de página:
```python
if response.text == last_page_content:
    break  # paginación terminada
```

**Links:** `soup.select('a[href*="/policiales/"]')` filtrado por `re.search(r'-n\d+$', href)` — los artículos tienen ID numérico al final

**Fecha + Título:** JSON-LD preferido sobre HTML
```python
scripts = nota_soup.find_all('script', type='application/ld+json')
for script in scripts:
    data = json.loads(script.string)
    if data.get('@type') == 'NewsArticle':
        fecha = datetime.fromisoformat(data['datePublished']).date()
        titulo = data['headline']
        break
# Fallback título: soup.find('h1', class_='tit-ficha')
```

**Contenido:**
```python
content_div = soup.find('article', class_='content')
raw_html = str(content_div)
paragraphs = content_div.find_all('p')
```

**Gotchas:**
- JSON-LD es más confiable que el HTML para fecha y título
- Filtrar links por `-n\d+$` para evitar links de navegación

---

### Jujuy al Momento

**URL crashscraper:** `https://www.jujuyalmomento.com/contenidos/policiales.html`
**URL femiscraper:** `https://jujuyalmomento.com/category/policiales` ⚠️ URL diferente — verificar

**Paginación:** `?page=N` (página 1 sin parámetro)
```python
url = "policiales.html" if pagina == 1 else f"policiales.html?page={pagina}"
```

**Links:** `soup.select('a[href*="-n"]')` — patrón `-n` en la URL

**Extracción — JSON-LD completo (título + fecha + contenido)**
```python
script_tag = soup.find('script', {'type': 'application/ld+json'})
json_data = json.loads(script_tag.string)
# Puede ser lista o dict
if isinstance(json_data, list):
    news = next((i for i in json_data if i.get('@type') == 'NewsArticle'), None)
else:
    news = json_data if json_data.get('@type') == 'NewsArticle' else None

titulo = news['headline']
fecha  = datetime.fromisoformat(news['datePublished'])
contenido = news['articleBody']   # ← texto directo, sin parsear HTML
```

**Contenido crudo (HTML):**
```python
article_content = (soup.find('article', class_='article-body')
                   or soup.find('div', class_='article-content'))
contenido_crudo = str(article_content)
```

**Gotchas:**
- `articleBody` en JSON-LD ya contiene el texto limpio — no hace falta parsear párrafos
- El JSON-LD puede ser una lista; buscar el item con `@type == 'NewsArticle'`

---

### El Submarino Jujuy

**URL crashscraper:** `https://elsubmarinojujuy.com.ar/tag/accidente/` (sección de accidentes)
**URL femiscraper:** `https://elsubmarino.net/category/policiales` ⚠️ dominio diferente — podría ser el mismo medio con nuevo dominio

**Paginación:** `page/N/` — termina con 404
```python
current_url = f"{tag_url}page/{page}/"
if response.status_code == 404:
    break
```

**Artículos en listado:**
```python
articles = soup.select('div.post-listing article.item-list')
url = article.select_one('h2.post-title a')['href']
```

**Fecha:** en el listado (no necesita GET al artículo para verificar fecha límite)
```python
date_tag = article_el.select_one('span.tie-date')
fecha = dateparser.parse(date_tag.get_text(), languages=['es'])
# Requiere: pip install dateparser
```

**Título del artículo:**
```python
titulo = soup.select_one('h1.post-title').get_text(strip=True)
```

**Contenido:**
```python
contenido_tag = soup.select_one('div.entry')
paragraphs = contenido_tag.find_all('p')
contenido = '\n'.join([p.get_text(strip=True) for p in paragraphs])
```

**Gotchas:**
- `dateparser` necesario — las fechas están en español ("12 de marzo de 2025")
- La fecha está disponible en el listado → verificar `FECHA_LIMITE` antes de hacer GET al artículo (más eficiente)
- El dominio puede haber cambiado: validar si `elsubmarino.net` usa la misma estructura HTML

---

### Pregón

**URL crashscraper:** `https://www.pregon.com.ar/Policial` (mayúscula)
**URL femiscraper:** `https://www.pregon.com.ar/category/policiales` ⚠️ verificar

**Estructura especial:** no tiene paginación HTML convencional — usa un endpoint AJAX para "Ver Más"

```python
# Endpoint AJAX
ajax_endpoint = "https://www.pregon.com.ar/CalledConsultasExternas.php"

# Payload
data = {
    "action": "Lastest",
    "ContentsExist": [lista_de_ids_ya_vistos],
    "quantity": 10,
    "section": 91   # sección policial
}
response = requests.post(ajax_endpoint, json=data, headers={
    'Content-Type': 'application/json',
    'Referer': seccion_url,
    'X-Requested-With': 'XMLHttpRequest'
})
# Responde: {"contenidos": [id1, id2, ...]}
# URL artículo: f"https://www.pregon.com.ar/nota/{contenido_id}/"
```

**Links en página inicial:** `soup.find_all("h4", class_="titulo")` → `enlace.find("a")['href']`

**Fecha:** JSON-LD con formato DD-MM-YYYY (¡no ISO!)
```python
fecha_str = json_data['datePublished']  # "17-06-2025"
dia, mes, anio = fecha_str.split('-')
fecha = datetime(int(anio), int(mes), int(dia))
```

**Título:** `soup.find("h1", class_="titulo").get_text(strip=True)`

**Contenido:** `soup.find("div", class_="texto")` → párrafos

**Gotchas:**
- La paginación es por AJAX, no por URL — hay que usar el endpoint con los IDs ya procesados
- El formato de fecha es DD-MM-YYYY, distinto a todos los demás (que usan ISO o datetime estándar)
- Verificar si la URL de femiscraper (`/category/policiales`) funciona o si sigue siendo `/Policial`

---

### Todo Jujuy

**URL crashscraper:** `https://www.todojujuy.com/policiales`
**URL femiscraper:** `https://todojujuy.com/category/policiales` ⚠️ verificar

**Paginación:** numérica en la ruta, **empieza en 0** (no en 1)
```python
url = f"{POLICIALES_URL}/{pagina}" if pagina > 0 else POLICIALES_URL
# página 0 = sin sufijo, página 1 = /1, página 2 = /2 ...
```

**Links:** `soup.find_all('a', href=re.compile(r'n\d+$'))`

**Fecha:** `span.news-headline__date` — formato "8 de mayo de 2025 - 12:16"
```python
match = re.search(r'(\d+)\s+de\s+(\w+)\s+de\s+(\d{4})', date_text)
meses = {'enero': 1, 'febrero': 2, ..., 'diciembre': 12}
fecha = datetime.date(año, meses[mes_nombre], dia)
```

**Título:** `soup.find('h1', class_='news-headline__title')`

**Contenido:** `soup.find('div', class_='col-12 col-lg-8')` → párrafos (filtrar "Copyright ©")

**Gotchas:**
- Paginación empieza en 0, no en 1 — el primero es sin número
- Filtrar párrafos con "Copyright ©" y "Sumate al Canal"

---

## Medios sin referencia en CrashScraper

Los siguientes medios no tienen implementación en CrashScraper.
Deben implementarse desde cero inspeccionando el HTML del sitio:

| Medio | URL policiales | Notas |
|---|---|---|
| **Portal del Norte** | portaldelnorte.com/category/policiales | WordPress típico — probablemente patrón estándar |
| **Jujuy Noticias** | jujuynoticias.com.ar/category/policiales | — |
| **Qué Pasa Jujuy** | quepasajujuy.com.ar/category/policiales | — |
| **Jujuy al Día** | jujuyaldia.com.ar/category/policiales | ⚠️ Bloquea bots — User-Agent browser obligatorio |

Para estos cuatro, el agente deberá inspeccionar el HTML antes de implementar.
Usar `_get()` con User-Agent browser y analizar la estructura antes de escribir selectores.

---

## Estrategias de extracción — resumen

| Medio | Fecha | Título | Contenido |
|---|---|---|---|
| El Tribuno | URL del artículo | `h2/h3.title` en listado | `article > p` |
| Somos Jujuy | JSON-LD `datePublished` | JSON-LD `headline` | `article.content > p` |
| Jujuy al Momento | JSON-LD `datePublished` | JSON-LD `headline` | JSON-LD `articleBody` ✨ |
| El Submarino | `span.tie-date` + dateparser | `h1.post-title` | `div.entry > p` |
| Pregón | JSON-LD `DD-MM-YYYY` | `h1.titulo` | `div.texto > p` |
| Todo Jujuy | `span.news-headline__date` regex ES | `h1.news-headline__title` | `div.col-12.col-lg-8 > p` |

**Patrón predominante:** JSON-LD (`application/ld+json`) es el método más confiable cuando está disponible.
Implementar siempre con fallback a selectores HTML.

---

## Registro de validación de URLs

**Verificado:** 2026-04-19 · User-Agent browser · requests 2.33.1 / bs4 4.14.3

| Medio | URL probada | HTTP | sel_matches | Divergencias vs spec | Estado |
|---|---|---|---|---|---|
| El Tribuno | https://www.eltribuno.com/jujuy/policiales | 200 | 17 | ninguna | ✅ usar crashscraper |
| El Submarino | https://elsubmarinojujuy.com.ar/tag/policial/ | 200 | 2 | dominio era `elsubmarino.net` | ✅ usar crashscraper (URL corregida) |
| Somos Jujuy | https://www.somosjujuy.com.ar/policiales/ | 200 | 39 | dominio era `somosjujuy.com` | ✅ usar crashscraper (URL corregida) |
| Jujuy al Momento | https://www.jujuyalmomento.com/contenidos/policiales.html | 200 | 125 | ruta era `/category/policiales` | ✅ usar crashscraper (URL corregida) |
| Pregón | https://www.pregon.com.ar/Policial | 200 | 5 | ruta era `/category/policiales` | ✅ usar crashscraper (URL corregida) |
| Todo Jujuy | https://www.todojujuy.com/policiales | 200 | 43 | ruta era `/category/policiales` | ✅ usar crashscraper (URL corregida) |
| Portal del Norte | https://portaldelnorte.com/category/policiales | 200 | n/a | sin referencia previa | ⚠️ reimplementar |
| Jujuy Noticias | https://jujuynoticias.com.ar/category/policiales | 200 | n/a | sin referencia previa | ⚠️ reimplementar |
| Qué Pasa Jujuy | https://www.quepasajujuy.com.ar/category/policiales | 200 | n/a | sin referencia previa | ⚠️ reimplementar |
| Jujuy al Día | https://www.jujuyaldia.com.ar/category/policiales | 200 | n/a | sin referencia previa | ⚠️ reimplementar |

---

## Patrones para medios sin referencia CrashScraper

> Inferidos de los snapshots HTML capturados durante `validate-sources` (2026-04-19).
> Los snapshots están en `tests/fixtures/html/<fuente>/listado.html`.

### Portal del Norte (`portaldelnorte`)

- **Selector artículos:** `div.mvp-post-add-story a`
- **URLs:** WordPress — `https://portaldelnorte.com/[slug]/`
- **Fecha:** no detectada en JSON-LD (parsear del contenido del artículo)
- **JSON-LD:** no disponible en listado
- **Paginación:** no visible en snapshot — posiblemente AJAX; probar `?page=2` o scroll infinito
- **Notas:** sin paginación clásica visible; verificar con GET manual a `?page=2` antes de implementar

### Jujuy Noticias (`jujuynoticias`)

- **Selector artículos:** `a.vw-post-box__link` dentro de `div.vw-post-box`
- **Items por página:** 9
- **URLs:** con fecha — `https://www.jujuynoticias.com.ar/YYYY/MM/DD/[slug]/` (fecha extraíble de URL)
- **JSON-LD:** CollectionPage presente pero sin artículos individuales — no útil
- **Paginación:** posiblemente AJAX; tiempo de carga alto (2423 ms)
- **Notas:** la fecha está en la URL, no hace falta parsear HTML para eso

### Qué Pasa Jujuy (`quepasajujuy`)

- **Selector artículos:** `article.item.news.withlink`
- **Items en snapshot:** 5
- **URLs:** relativas — `https://www.quepasajujuy.com.ar/policiales/[slug]/`
- **JSON-LD:** WebPage de sección (no artículos)
- **Paginación:** no visible en snapshot — probar `?page=2`
- **Notas:** pocas noticias en el snapshot; posible paginación oculta o carga AJAX

### Jujuy al Día (`jujuyaldia`)

- **Selector artículos:** `article.l-post.small-post`
- **Items en snapshot:** 6
- **URLs:** WordPress con fecha — `https://www.jujuyaldia.com.ar/YYYY/MM/DD/[slug]/`
- **JSON-LD:** wrapper presente pero vacío — parsear HTML directamente
- **Paginación:** estándar WordPress `/page/N/` ✅
- **Notas:** ⚠️ requiere User-Agent browser (REQ-SCR-04); tamaño de respuesta alto (725 KB); la fecha está en la URL
