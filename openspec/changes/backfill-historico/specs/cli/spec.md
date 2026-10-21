## ADDED Requirements

### Requirement: Flags de ventana histórica en scrape

`python -m femiscraper.main scrape` SHALL aceptar `--desde <YYYY-MM-DD>` y
`--hasta <YYYY-MM-DD>` para acotar la corrida a una ventana histórica,
overrideando `FECHA_LIMITE` solo para esa invocación.

#### Scenario: Backfill desde una fecha
- **WHEN** se ejecuta `scrape --fuente jujuyaldia --desde 2021-01-01`
- **THEN** el scraper usa `2021-01-01` como piso en lugar de `FECHA_LIMITE`

#### Scenario: Ventana acotada en ambos extremos
- **WHEN** se ejecuta `scrape --fuente pregon --desde 2021-01-01 --hasta 2021-12-31`
- **THEN** solo se persisten artículos con `fecha` dentro del rango

#### Scenario: La ingesta diaria conserva su piso
- **WHEN** se ejecuta `scrape` sin `--desde` ni `--hasta`
- **THEN** el scraper usa `FECHA_LIMITE` como piso, sin cambios
