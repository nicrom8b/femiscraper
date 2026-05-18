## ADDED Requirements

### Requirement: NoticiaRepository expone muestreo aleatorio por fuente
`NoticiaRepository` SHALL exponer un método `muestrear_fuente(fuente: str, n: int, seed: int) -> list[Noticia]` que retorne hasta `n` artículos aleatorios de la fuente indicada usando `random.seed(seed)` para garantizar reproducibilidad.

#### Scenario: Fuente con artículos suficientes
- **WHEN** la fuente tiene >= N artículos y se llama `repository.muestrear_fuente(fuente, n, seed)`
- **THEN** se retornan exactamente N artículos de esa fuente

#### Scenario: Fuente con menos artículos que N
- **WHEN** la fuente tiene 0 < count < N artículos
- **THEN** se retornan todos los artículos disponibles de esa fuente (sin levantar excepción)

#### Scenario: Fuente sin artículos
- **WHEN** la fuente no tiene ningún artículo en la BD
- **THEN** se retorna una lista vacía sin levantar excepción

#### Scenario: Mismo seed retorna el mismo conjunto
- **WHEN** se llama `muestrear_fuente(fuente, n, seed)` dos veces con los mismos argumentos contra el mismo estado de BD
- **THEN** ambas llamadas retornan exactamente el mismo conjunto de artículos (mismos IDs)

### Requirement: DatasetSampler extrae muestra estratificada por fuente
El sistema SHALL implementar `DatasetSampler` en `femiscraper/dataset/sampler.py`. La clase SHALL recibir un `NoticiaRepository`, un `n` (default 30) y un `seed` (default 42) por constructor, y SHALL delegar el muestreo en `repository.muestrear_fuente()` — NO SHALL ejecutar queries SQLAlchemy directas.

#### Scenario: Muestreo de todas las fuentes
- **WHEN** se llama `sampler.sample()` sin argumentos
- **THEN** se invoca `repository.muestrear_fuente(fuente, n, seed)` una vez por cada fuente declarada en `_SCRAPER_FACTORIES`, y se retorna la concatenación de los resultados

#### Scenario: Acumulación de warnings
- **WHEN** una o más fuentes retornan menos de N artículos (incluido 0)
- **THEN** `SampleResult.warnings` incluye el nombre de cada fuente afectada con la cantidad real disponible

#### Scenario: Reproducibilidad con mismo seed
- **WHEN** se llama `sampler.sample()` dos veces con el mismo seed contra el mismo estado de BD
- **THEN** ambas llamadas retornan exactamente el mismo conjunto de artículos (mismos IDs en el mismo orden)

#### Scenario: Seeds distintos producen resultados distintos
- **WHEN** se llama `sampler.sample()` con seed=42 y luego con seed=99
- **THEN** los conjuntos de artículos resultantes difieren

#### Scenario: Filtro por fuente
- **WHEN** se llama `sampler.sample(fuente="eltribuno")`
- **THEN** solo se invoca `repository.muestrear_fuente("eltribuno", ...)` y todos los artículos retornados tienen `fuente == "eltribuno"`

### Requirement: DatasetSampler exporta CSV para etiquetado
El sistema SHALL implementar `DatasetSampler.export_csv(noticias, output)` que escriba un archivo CSV con encoding UTF-8 BOM, columnas fijas y columnas vacías para anotación, y retorne un `SampleResult` con estadísticas del muestreo.

#### Scenario: Columnas del CSV en orden correcto
- **WHEN** se llama `export_csv` con una lista de noticias
- **THEN** el CSV resultante tiene exactamente estas columnas en este orden: `id, fuente, fecha, url, titulo, contenido, etiqueta, notas`

#### Scenario: Encoding UTF-8 BOM
- **WHEN** el CSV contiene caracteres con tilde o ñ
- **THEN** el archivo se escribe con BOM (`utf-8-sig`) y los caracteres se preservan correctamente

#### Scenario: Contenido truncado a 1000 caracteres
- **WHEN** un artículo tiene `contenido` de más de 1000 caracteres
- **THEN** en el CSV la columna `contenido` contiene exactamente los primeros 1000 caracteres del texto original

#### Scenario: Columnas de anotación vacías
- **WHEN** se exporta el CSV
- **THEN** las columnas `etiqueta` y `notas` están vacías para todas las filas

#### Scenario: Orden de filas agrupado por fuente y fecha DESC
- **WHEN** el CSV contiene artículos de múltiples fuentes
- **THEN** las filas están agrupadas por `fuente` y dentro de cada grupo ordenadas por `fecha` descendente
