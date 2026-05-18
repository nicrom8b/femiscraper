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

### Requirement: Comando sample exporta muestra para etiquetado
`python -m femiscraper.main sample` SHALL aceptar `--n` (default **48**), `--output` (default `dataset_labels.csv`), `--seed` (default 42) y `--fuente` (opcional), invocar `DatasetSampler` y escribir el CSV de salida. Al finalizar SHALL imprimir un resumen con el total de artículos por fuente y la ruta del archivo generado.

Las fuentes donde se tomaron todos los artículos disponibles (i.e. `disponibles < n`) SHALL imprimirse con el sufijo literal `"(todas las disponibles)"` en la línea correspondiente del resumen. SHALL NO usarse el símbolo `⚠` ni el término "warning" en el output para este caso.

El resumen SHALL incluir una línea final con la forma `"Fuentes chicas (< <n> disponibles): <lista separada por coma>"` cuando haya al menos una fuente chica.

#### Scenario: Sample básico con defaults
- **WHEN** se ejecuta `python -m femiscraper.main sample`
- **THEN** se genera `dataset_labels.csv` con hasta 48 artículos por fuente y seed=42, y se imprime el resumen con totales por fuente

#### Scenario: Sample con parámetros personalizados
- **WHEN** se ejecuta `python -m femiscraper.main sample --n 60 --output etiquetado_v1.csv --seed 99`
- **THEN** se genera `etiquetado_v1.csv` con hasta 60 artículos por fuente usando seed=99

#### Scenario: Sample filtrado por fuente
- **WHEN** se ejecuta `python -m femiscraper.main sample --fuente eltribuno`
- **THEN** el CSV contiene solo artículos de `eltribuno`

#### Scenario: Fuente chica se reporta como info
- **WHEN** una fuente tiene `disponibles < n` (ej. `elsubmarino=32` con `n=48`)
- **THEN** la línea correspondiente del resumen termina con `"(todas las disponibles)"` y NO con `⚠`
- **AND** el resumen incluye una línea `"Fuentes chicas (< 48 disponibles): elsubmarino, ..."` al final

#### Scenario: Sin fuentes chicas no se imprime la línea final
- **WHEN** todas las fuentes tienen `disponibles >= n`
- **THEN** el resumen NO incluye la línea `"Fuentes chicas (...)"`.

#### Scenario: Fuente desconocida reporta error
- **WHEN** se ejecuta `python -m femiscraper.main sample --fuente fuenteInexistente`
- **THEN** el CLI imprime un mensaje de error indicando las fuentes válidas (las de `_SCRAPER_FACTORIES`) y termina con código de salida no-cero
- **AND** no se crea ningún archivo CSV
