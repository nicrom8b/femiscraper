## Context

URL: `https://www.pregon.com.ar/Policial` (validada 2026-04-19, 5 links en página inicial).
El medio más complejo del corpus: paginación por AJAX con endpoint `CalledConsultasExternas.php`.
Formato de fecha no estándar: DD-MM-YYYY en JSON-LD (único en el corpus).

## Goals / Non-Goals

**Goals:**
- Implementar `PregonScraper` con paginación AJAX correcta
- Tests unitarios de la construcción del payload y parseo de fecha DD-MM-YYYY
- Test de integración con DB real

**Non-Goals:**
- Otras secciones de Pregón
- Caché de IDs entre ejecuciones (el scraper arranca desde cero cada vez)

## Decisions

### D1: Paginación AJAX con acumulación de IDs

```python
ids_vistos = []
# Página inicial: links de h4.titulo -> a['href']
# Loop:
payload = {
    "action": "Lastest",
    "ContentsExist": ids_vistos,
    "quantity": 10,
    "section": 91
}
response = self._session.post(AJAX_URL, json=payload, headers={...})
data = response.json()
nuevos_ids = data.get("contenidos", [])
if not nuevos_ids:
    break
ids_vistos.extend(nuevos_ids)
```
Stop cuando AJAX devuelve lista vacía.

### D2: URL de artículo desde ID

`f"https://www.pregon.com.ar/nota/{id}/"` — construir URL sin hacer GET previo.

### D3: Fecha DD-MM-YYYY desde JSON-LD

```python
fecha_str = json_data['datePublished']  # "17-06-2025"
dia, mes, anio = fecha_str.split('-')
fecha = date(int(anio), int(mes), int(dia))
```
Si el formato falla → descartar artículo como inválido.

### D4: Headers del POST AJAX

```python
{
    'Content-Type': 'application/json',
    'Referer': 'https://www.pregon.com.ar/Policial',
    'X-Requested-With': 'XMLHttpRequest'
}
```
Sin estos headers, el endpoint puede rechazar el POST.

### D5: Verificar FECHA_LIMITE en artículo (no en listado)

La página inicial y el AJAX no exponen la fecha directamente — solo se conoce al parsear el artículo. Esto hace que el scraper sea menos eficiente (tiene que bajar más artículos para encontrar el límite temporal).

### D6: `repo.existe(url)` antes de GET

REQ-SCR-02. URL construida desde ID antes de hacer GET → se puede verificar existencia antes del request.

## Risks / Trade-offs

- **El endpoint AJAX puede cambiar** (`section: 91` hardcodeado) → si Pregón reorganiza secciones, el scraper deja de funcionar. Mitigación: documentar el ID en el código con un comentario.
- **Sin fecha en el listado** → no se puede hacer early-stop por FECHA_LIMITE; hay que procesar todos los artículos hasta encontrar uno fuera del rango.

## Migration Plan

Sin migración. Aditivo.
