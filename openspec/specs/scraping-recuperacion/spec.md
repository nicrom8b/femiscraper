# Recuperación de huecos de ingesta Spec

## Purpose

Define los modos de `scrape` que recuperan notas de medios que solo exponen sus últimas páginas: recorrido por ids correlativos en `jujuyalmomento` y descubrimiento por sitemap en `pregon`.

## Requirements

### Requirement: Recuperación de Jujuy al Momento por rango de ids
`JujuyAlMomentoScraper` construido con `ids` SHALL recorrer ese rango en lugar
del listado: resolver `https://www.jujuyalmomento.com/-n<ID>` con un HEAD sin
seguir redirecciones, descartar los ids que no redirigen a una nota (`-n<ID>`
al final del `Location`), saltear las URLs canónicas ya guardadas y devolver
solo las notas con `articleSection` Policiales cuya fecha cae en
`[piso, fecha_hasta]`.

#### Scenario: Recorrido de un rango
- **WHEN** se corre `scrape --fuente jujuyalmomento --ids 100-103`
- **AND** el 100 es de Policiales, el 101 de otra sección, el 102 ya está guardado y el 103 no existe
- **THEN** se guarda solo la nota 100, con su URL canónica
- **AND** no se baja la página de la 102 ni la de la 103

### Requirement: Recuperación de Pregón por sitemap
`PregonScraper` construido con `sitemap=True` y `fecha_desde` SHALL tomar del
sitemap las notas de id positivo cuyo año/mes en la URL cae en la ventana,
saltear las que ya están en la base con cualquier URL que empiece por
`https://www.pregon.com.ar/nota/<id>/`, y devolver solo las de sección
POLICIAL con fecha en `[fecha_desde, fecha_hasta]`.

#### Scenario: Notas de agencia y ya guardadas
- **WHEN** el sitemap lista una nota de agencia (id negativo), una propia ya guardada con otro slug y una propia de Policial nueva
- **THEN** solo se baja y se devuelve la propia nueva

### Requirement: Validación de los modos de recuperación en el CLI
`scrape` SHALL rechazar `--ids` con una fuente distinta de `jujuyalmomento`,
`--sitemap` con una fuente distinta de `pregon` y `--sitemap` sin `--desde`.

#### Scenario: Flag con la fuente equivocada
- **WHEN** se corre `scrape --fuente eltribuno --ids 1-2`
- **THEN** el comando termina con código 1 y un mensaje de error, sin scrapear
