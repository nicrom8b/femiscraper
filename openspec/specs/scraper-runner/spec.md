# Scraper Runner Spec

## Purpose

Define el contrato del orquestador de scrapers (`ScraperRunner`) que coordina la ejecución de múltiples `BaseScraper`, aplica el pipeline de transformación, persiste resultados mediante el repositorio, y recopila métricas de ejecución por fuente.

## Requirements

### Requirement: ScraperRunner orquesta scrapers y persiste resultados
`ScraperRunner` SHALL recibir una lista de instancias `BaseScraper`, un `NoticiaRepository`, y ejecutar cada scraper en orden: para cada `RawArticle` yielded, aplicar el pipeline (clean_text + normalize_date), llamar a `repo.guardar()`, y acumular `ScrapeStats` por fuente. Errores en un scraper individual NO deben detener la ejecución de los siguientes.

#### Scenario: Artículo nuevo guardado correctamente
- **WHEN** un scraper yielda un `RawArticle` con fecha >= FECHA_LIMITE y URL no existente
- **THEN** el runner llama `repo.guardar()`, recibe `GuardarResult.GUARDADA`, e incrementa `stats.guardadas`

#### Scenario: Artículo duplicado contabilizado
- **WHEN** un scraper yielda un `RawArticle` cuya URL ya existe en la base de datos
- **THEN** el runner recibe `GuardarResult.DUPLICADA` e incrementa `stats.duplicadas`

#### Scenario: Artículo inválido (fecha fuera de rango) descartado
- **WHEN** `normalize_date()` retorna `None` para un artículo (fecha anterior a FECHA_LIMITE o ausente)
- **THEN** el runner no llama a `repo.guardar()` e incrementa `stats.invalidas`

#### Scenario: Fallo de scraper no detiene la corrida
- **WHEN** un scraper lanza una excepción durante su ejecución
- **THEN** el runner loguea el error, registra el scraper como fallido, y continúa con el siguiente scraper

### Requirement: ScrapeStats reporta métricas por fuente
`ScrapeStats` SHALL ser un dataclass con campos `fuente: str`, `guardadas: int`, `duplicadas: int`, `invalidas: int`. El runner SHALL retornar una lista de `ScrapeStats` (uno por fuente ejecutada).

#### Scenario: Stats reflejan resultados reales
- **WHEN** el runner completa la ejecución de un scraper con N artículos
- **THEN** `stats.guardadas + stats.duplicadas + stats.invalidas == N` (toda artículo procesado se refleja en una categoría)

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

### Requirement: ScraperRunner pasa el repositorio a cada scraper para skip temprano
`ScraperRunner._scrape_into` SHALL invocar `scraper.scrape(repo=repo)`, pasando el `NoticiaRepository` de la sesión del thread. Todo `BaseScraper.scrape()` SHALL aceptar `repo: NoticiaRepository | None = None` y, si `repo` no es `None` y `repo.existe(url)` es verdadero para la URL de un artículo del listado, SHALL saltear la descarga del detalle de ese artículo (no hacer GET) sin yieldearlo. El dedup por `repo.guardar()` al persistir SHALL mantenerse sin cambios como mecanismo de respaldo.

#### Scenario: Artículo ya existente no se vuelve a descargar
- **WHEN** el listado de una fuente incluye una URL que ya existe en la base de datos
- **THEN** el scraper no hace GET al detalle de esa URL y no la yieldea, pero continúa procesando el resto del listado

#### Scenario: Artículo nuevo se descarga normalmente
- **WHEN** el listado incluye una URL que no existe en la base de datos
- **THEN** el scraper hace GET al detalle, lo parsea y lo yieldea como antes

#### Scenario: repo=None no rompe el scraper
- **WHEN** `scrape()` es invocado sin `repo` (o con `repo=None`)
- **THEN** el scraper funciona igual que hoy, sin ningún skip previo al fetch
