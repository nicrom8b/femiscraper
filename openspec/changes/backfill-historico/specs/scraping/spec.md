## ADDED Requirements

### Requirement: Ventana de fechas en los scrapers

El `BaseScraper` SHALL aceptar, además del piso `fecha_limite`, una ventana
opcional `[fecha_desde, fecha_hasta]`. Cuando la ventana está presente, el
scraper SHALL incluir artículos dentro de ese rango y SHALL poder paginar más
allá de `fecha_limite` para alcanzarlo.

#### Scenario: Ventana acota el rango persistido
- **WHEN** se ejecuta un scraper con `fecha_desde=2021-01-01` y `fecha_hasta=2021-12-31`
- **THEN** solo se persisten artículos con `fecha` dentro de ese rango

#### Scenario: Sin ventana se mantiene el comportamiento actual
- **WHEN** se ejecuta un scraper sin `fecha_desde` ni `fecha_hasta`
- **THEN** el scraper pagina hacia atrás hasta `fecha_limite`, igual que hoy

### Requirement: Descubrimiento por sub-sitemap mensual

WHERE la fuente expone sitemaps mensuales, the system SHALL descubrir los
artículos recorriendo los sub-sitemaps del rango solicitado en lugar de paginar
el listado del frontend, incluyendo fuentes cuyo archivo solo es alcanzable por
esa vía.

#### Scenario: somosjujuy por sub-sitemaps
- **WHEN** se corre el backfill de `somosjujuy` con `--desde` anterior a la
  profundidad del frontend
- **THEN** el scraper recorre los sub-sitemaps mensuales disponibles y recupera
  artículos de la sección policiales de esos meses

#### Scenario: todojujuy por sub-sitemaps comprimidos
- **WHEN** se corre el backfill de `todojujuy`
- **THEN** el scraper descomprime los sub-sitemaps `.xml.gz` del rango y
  recupera los artículos correspondientes

#### Scenario: Un sub-sitemap vacío o ausente no corta la corrida
- **WHEN** un mes del rango no tiene sub-sitemap disponible
- **THEN** el scraper continúa con los meses restantes sin fallar
