## ADDED Requirements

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
