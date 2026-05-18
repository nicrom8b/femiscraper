## ADDED Requirements

### Requirement: Comando sample exporta muestra para etiquetado
`python -m femiscraper.main sample` SHALL aceptar `--n`, `--output`, `--seed` y `--fuente` (opcional), invocar `DatasetSampler` y escribir el CSV de salida. Al finalizar SHALL imprimir un resumen con el total de artículos por fuente y la ruta del archivo generado.

#### Scenario: Sample básico con defaults
- **WHEN** se ejecuta `python -m femiscraper.main sample`
- **THEN** se genera `dataset_labels.csv` con hasta 30 artículos por fuente y seed=42, y se imprime el resumen con totales por fuente

#### Scenario: Sample con parámetros personalizados
- **WHEN** se ejecuta `python -m femiscraper.main sample --n 50 --output etiquetado_v1.csv --seed 99`
- **THEN** se genera `etiquetado_v1.csv` con hasta 50 artículos por fuente usando seed=99

#### Scenario: Sample filtrado por fuente
- **WHEN** se ejecuta `python -m femiscraper.main sample --fuente eltribuno`
- **THEN** el CSV contiene solo artículos de `eltribuno`

#### Scenario: Fuente con menos artículos que N
- **WHEN** una fuente tiene menos artículos que `--n`
- **THEN** el resumen impreso incluye una advertencia (`⚠`) para esa fuente indicando la cantidad real disponible

#### Scenario: Fuente desconocida reporta error
- **WHEN** se ejecuta `python -m femiscraper.main sample --fuente fuenteInexistente`
- **THEN** el CLI imprime un mensaje de error indicando las fuentes válidas (las de `_SCRAPER_FACTORIES`) y termina con código de salida no-cero
- **AND** no se crea ningún archivo CSV
