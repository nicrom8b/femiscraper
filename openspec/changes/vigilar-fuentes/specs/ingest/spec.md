## MODIFIED Requirements

### Requirement: Resumen estructurado y exit codes

Al terminar, el pipeline SHALL imprimir un resumen con una línea por stage (estado, intentos, counts, duración), los avisos de cada stage debajo de su línea (`AVISO <texto>`) y una línea final `TOTAL:` con `ok`, `ok con avisos (N)` o `FALLO` y la duración total. Los avisos SHALL NOT cambiar el estado ni el código de salida: el proceso SHALL salir con código 0 si el pipeline completó (con o sin avisos) o hizo skip por lock, y 1 si un stage agotó reintentos.

#### Scenario: resumen tras corrida exitosa
- **WHEN** el pipeline completa los stages sin avisos
- **THEN** stdout contiene una línea por stage y una línea `TOTAL:` con `ok`

#### Scenario: resumen con avisos
- **WHEN** el stage `scrape` devuelve dos avisos
- **THEN** stdout contiene las dos líneas `AVISO`, la línea `TOTAL:` dice `ok con avisos (2)` y el proceso sale con 0

#### Scenario: exit code ante fallo definitivo
- **WHEN** un stage agota reintentos
- **THEN** el proceso sale con código 1 y la línea `TOTAL:` contiene `FALLO`

## ADDED Requirements

### Requirement: El stage scrape avisa por medio
El stage `scrape` SHALL devolver un aviso por cada scraper cuyo `ScrapeStats.error` no sea `None` (`<fuente>: el scraper falló (<error>)`) y por cada medio corrido cuyo hueco actual sin notas guardadas supere su umbral, o que no tenga ninguna nota (`<fuente>: sin notas nuevas desde <fecha> (<n> días; umbral <u>)`). El umbral de cada medio SHALL ser `max(settings.ALERTA_FUENTE_DIAS, 2 × p90)` de sus huecos entre días con notas de los últimos 90 días, o `ALERTA_FUENTE_DIAS` si hay menos de 5 huecos.

#### Scenario: scraper caído
- **WHEN** el scraper de `quepasajujuy` falla con un 403 en el listado
- **THEN** el resumen incluye `AVISO quepasajujuy: el scraper falló (...)` y las etapas siguientes corren

#### Scenario: medio sin publicar
- **WHEN** la última nota guardada de `pregon` es de hace 16 días y su umbral es 8
- **THEN** el resumen incluye `AVISO pregon: sin notas nuevas desde <fecha> (16 días; umbral 8)`

#### Scenario: medio chico con huecos normales largos
- **WHEN** `portaldelnorte` lleva 15 días sin notas y su p90 de huecos es 13 (umbral 26)
- **THEN** no hay aviso para `portaldelnorte`

#### Scenario: medio al día
- **WHEN** un medio guardó una nota hace 1 día
- **THEN** no hay aviso para ese medio
