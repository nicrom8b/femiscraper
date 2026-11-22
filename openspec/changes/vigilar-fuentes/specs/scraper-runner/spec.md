## MODIFIED Requirements

### Requirement: ScrapeStats reporta métricas por fuente
`ScrapeStats` SHALL ser un dataclass con campos `fuente: str`, `guardadas: int`, `duplicadas: int`, `invalidas: int` y `error: str | None` (default `None`). El runner SHALL retornar una lista de `ScrapeStats` (uno por fuente ejecutada).

#### Scenario: Stats reflejan resultados reales
- **WHEN** el runner completa la ejecución de un scraper con N artículos
- **THEN** `stats.guardadas + stats.duplicadas + stats.invalidas == N` y `stats.error is None`

### Requirement: Fallo de un scraper no cancela los demás en modo concurrente
Un scraper que lanza una excepción SHALL quedar registrado como fallido: su `ScrapeStats` conserva los conteos alcanzados y lleva en `error` el tipo y el mensaje de la excepción. La ejecución de los demás scrapers no se interrumpe.

#### Scenario: Excepción en un scraper aislada e identificada
- **WHEN** un scraper lanza `RuntimeError("GET falló")` durante su ejecución
- **THEN** los demás scrapers terminan normalmente
- **AND** el `ScrapeStats` del fallido tiene `error == "RuntimeError: GET falló"`
