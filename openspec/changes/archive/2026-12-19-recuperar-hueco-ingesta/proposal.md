## Why

Entre el 22/11/2026 13:00 y el 18/12/2026 13:45 no corrió ninguna ingesta
(problema de disco del servidor, ya resuelto). Al retomarse, los medios con
archivo navegable se recuperaron con `scrape --desde/--hasta`, pero dos medios
solo exponen sus últimas páginas y quedaron con hueco (verificado el 2026-12-19):

| Medio | Hueco | Vía alternativa |
|---|---|---|
| `jujuyalmomento` | notas del 23/11 al 15/12 (ids `n210262`–`n211274`) | La URL `https://www.jujuyalmomento.com/-n<ID>` responde 301 a la URL canónica; un id inexistente redirige a la home. La sección está en `articleSection` del JSON-LD (`"Policiales"`). El primer segmento de la URL es un tag, no la sección |
| `pregon` | notas propias del 06/11 al 09/12 | `https://www.pregon.com.ar/sitemap.xml` lista las notas (sin fecha ni sección; el mes va en la URL). Propias: id positivo; agencia: negativo. Sección en `articleSection` (`"POLICIAL"`) |

En Pregón las URLs guardadas no coinciden con las del sitemap: el listado
trae a veces el slug truncado (`/nota/31399/2026/12/no-habia`), así que la
deduplicación por URL exacta no alcanza y hay que comparar por id de nota.

`eltribuno` y `quepasajujuy` no tienen vía y quedan fuera de alcance.

## What Changes

- **`scrape --fuente jujuyalmomento --ids DESDE-HASTA`**: recorre los ids,
  resuelve cada uno con un HEAD sin seguir la redirección, saltea los ya
  guardados (URL canónica) y los inexistentes, baja el resto con el parseo de
  siempre y se queda con los de `articleSection` Policiales.
- **`scrape --fuente pregon --sitemap --desde ... [--hasta ...]`**: toma del
  sitemap las notas propias cuyo mes (en la URL) cae en la ventana, saltea las
  que ya están en la base por id (`/nota/<id>/`), baja el resto con el parseo
  de siempre y se queda con las de sección POLICIAL dentro de la ventana.
- **`NoticiaRepository.existe_prefijo(prefijo)`**: deduplicación por prefijo
  de URL, para el caso de Pregón.
- **`BaseScraper._pedido`**: el pedido con reintentos devuelve la respuesta,
  para leer el `Location` de un HEAD. `_get`/`_post` no cambian.
- Las notas recuperadas entran sin clasificar, iguales a las de la ingesta
  normal (misma fuente, URL, fecha, contenido); la ingesta programada las
  clasifica, embebe y extrae.

## Fuera de alcance

- `eltribuno` y `quepasajujuy` (sin vía de recuperación).
- Corregir el slug truncado del listado de Pregón en la ingesta diaria.
- Sin cambios de schema.
