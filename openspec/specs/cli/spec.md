# CLI Spec

## Purpose

Define el contrato de la interfaz de línea de comandos de femiscraper (`python -m femiscraper.main`). Expone los comandos `scrape` y `stats` para operar sobre los scrapers y la base de datos.

## Requirements

### Requirement: Comando scrape ejecuta uno o todos los scrapers
`python -m femiscraper.main scrape` SHALL aceptar `--fuente <id>` para ejecutar un scraper específico, o `--all` para ejecutar los 10 scrapers. La flag `--fuente` y `--all` son mutuamente excluyentes. Al menos una de las dos es obligatoria.

#### Scenario: Scrape de fuente única
- **WHEN** se ejecuta `python -m femiscraper.main scrape --fuente somosjujuy`
- **THEN** solo el scraper de `somosjujuy` se ejecuta, y al finalizar se imprime un resumen con `ScrapeStats` para esa fuente

#### Scenario: Scrape de todos los medios
- **WHEN** se ejecuta `python -m femiscraper.main scrape --all`
- **THEN** los 10 scrapers se ejecutan en secuencia, y al finalizar se imprime un resumen con `ScrapeStats` por fuente

#### Scenario: Segunda corrida detecta duplicados
- **WHEN** se ejecuta `scrape --fuente <id>` por segunda vez (mismos artículos ya en BD)
- **THEN** `stats.duplicadas > 0` y `stats.guardadas == 0`

#### Scenario: Fuente desconocida reporta error
- **WHEN** se ejecuta `python -m femiscraper.main scrape --fuente fuenteInexistente`
- **THEN** el CLI imprime un mensaje de error indicando las fuentes válidas y termina con código de salida no-cero

### Requirement: Comando stats muestra totales del repositorio
`python -m femiscraper.main stats` SHALL conectarse a la base de datos y mostrar por fuente: cantidad total de noticias, fecha más antigua y fecha más reciente.

#### Scenario: Stats con datos en la BD
- **WHEN** la base de datos contiene noticias y se ejecuta `python -m femiscraper.main stats`
- **THEN** el CLI imprime una tabla con columnas fuente, total, oldest, newest ordenada por total descendente

#### Scenario: Stats con BD vacía
- **WHEN** la base de datos no contiene noticias
- **THEN** el CLI imprime un mensaje indicando que no hay noticias registradas
