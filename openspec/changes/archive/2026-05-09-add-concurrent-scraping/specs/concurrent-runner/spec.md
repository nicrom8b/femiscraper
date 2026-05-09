## ADDED Requirements

### Requirement: ScraperRunner ejecuta scrapers en paralelo con ThreadPoolExecutor
`ScraperRunner` SHALL aceptar un parámetro `max_workers: int` (default: número de scrapers recibidos) y ejecutar cada scraper en un thread separado usando `ThreadPoolExecutor`. La interfaz pública (`run() -> list[ScrapeStats]`) SHALL mantenerse sin cambios.

#### Scenario: Scrapers corren en paralelo
- **WHEN** `ScraperRunner.run()` es invocado con N scrapers y `max_workers >= N`
- **THEN** todos los scrapers arrancan antes de que cualquiera termine (ejecución solapada observable por timestamps de log)

#### Scenario: max_workers limita concurrencia
- **WHEN** `ScraperRunner` se instancia con `max_workers=2` y 10 scrapers
- **THEN** como máximo 2 scrapers corren simultáneamente en cualquier momento

#### Scenario: Retorno de ScrapeStats completo
- **WHEN** todos los futures completan (con o sin errores)
- **THEN** `run()` retorna una lista de `ScrapeStats` con una entrada por cada scraper ejecutado

### Requirement: Fallo de un scraper no cancela los demás en modo concurrente
Un scraper que lanza una excepción en su future SHALL ser registrado como fallido con `ScrapeStats` de ceros, sin interrumpir la ejecución de los otros futures en curso.

#### Scenario: Excepción en un future aislada
- **WHEN** un scraper lanza una excepción durante su ejecución en un thread
- **THEN** los demás scrapers continúan ejecutándose hasta completar, y el scraper fallido aparece en el resultado con `guardadas=0`, `duplicadas=0`, `invalidas=0`

### Requirement: Cada scraper usa sesión de BD independiente
Para garantizar thread-safety, cada scraper SHALL recibir una sesión SQLAlchemy creada dentro de su propio thread, no compartida con otros scrapers concurrentes.

#### Scenario: Sin contención de sesión entre threads
- **WHEN** dos o más scrapers intentan llamar a `repo.guardar()` simultáneamente
- **THEN** cada llamada opera sobre su propia sesión y transacción, sin deadlock ni corrupción de estado
