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
