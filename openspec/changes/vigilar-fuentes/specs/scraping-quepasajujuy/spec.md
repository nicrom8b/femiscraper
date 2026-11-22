## ADDED Requirements

### Requirement: quepasajujuy se identifica con un User-Agent propio
`QuePasaJujuyScraper` SHALL usar por defecto el User-Agent `femiscraper/1.0 (investigación académica UNJu)`, porque el sitio rechaza con 403 los User-Agent de navegador (verificado el 2026-11-22; su `robots.txt` permite el acceso). Los demás scrapers SHALL conservar su User-Agent.

#### Scenario: User-Agent del scraper
- **WHEN** se construye `QuePasaJujuyScraper` sin `user_agent`
- **THEN** su sesión envía `User-Agent: femiscraper/1.0 (investigación académica UNJu)`
- **AND** un scraper de otro medio sigue enviando el User-Agent por defecto
