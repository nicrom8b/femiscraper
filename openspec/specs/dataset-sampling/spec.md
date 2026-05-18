# Dataset Sampling Spec

## Purpose

Define el contrato para muestrear artículos almacenados y exportarlos como CSV reproducible para etiquetado manual (gold standard).

## Requirements

### Requirement: NoticiaRepository expone conteo por fuente
`NoticiaRepository` SHALL exponer un método `contar_por_fuente(fuente: str) -> int` que retorne el total de artículos almacenados para esa fuente.

#### Scenario: Fuente con artículos
- **WHEN** la fuente tiene N artículos en la BD y se llama `repository.contar_por_fuente(fuente)`
- **THEN** se retorna N

#### Scenario: Fuente sin artículos
- **WHEN** la fuente no tiene ningún artículo en la BD
- **THEN** se retorna `0` sin levantar excepción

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

### Requirement: SampleResult expone estadísticas por fuente y fuentes chicas
El sistema SHALL exponer el dataclass `FuenteStats(fuente: str, disponibles: int, muestreados: int, todas: bool)` en `femiscraper/dataset/sampler.py`. `SampleResult` SHALL incluir `por_fuente: list[FuenteStats]` y `fuentes_chicas: list[str]` con los nombres de las fuentes donde `muestreados < n_solicitado`.

#### Scenario: FuenteStats refleja muestreo exacto
- **WHEN** una fuente tiene 100 artículos disponibles y se muestrean 48
- **THEN** el `FuenteStats` correspondiente tiene `disponibles=100`, `muestreados=48`, `todas=False`

#### Scenario: FuenteStats refleja fuente chica
- **WHEN** una fuente tiene 13 artículos disponibles y se solicitan 48
- **THEN** el `FuenteStats` correspondiente tiene `disponibles=13`, `muestreados=13`, `todas=True`
- **AND** el nombre de la fuente está en `SampleResult.fuentes_chicas`

#### Scenario: Fuente vacía es chica
- **WHEN** una fuente tiene 0 artículos disponibles y se solicitan 48
- **THEN** el `FuenteStats` correspondiente tiene `disponibles=0`, `muestreados=0`, `todas=True`
- **AND** el nombre de la fuente está en `SampleResult.fuentes_chicas`

### Requirement: DatasetSampler extrae muestra estratificada por fuente
El sistema SHALL implementar `DatasetSampler` en `femiscraper/dataset/sampler.py`. La clase SHALL recibir un `NoticiaRepository`, un `n` (default **48**) y un `seed` (default 42) por constructor, y SHALL delegar el muestreo en `repository.muestrear_fuente()` — NO SHALL ejecutar queries SQLAlchemy directas.

#### Scenario: Muestreo de todas las fuentes
- **WHEN** se llama `sampler.sample()` sin argumentos
- **THEN** se invoca `repository.muestrear_fuente(fuente, n, seed)` una vez por cada fuente declarada en `_SCRAPER_FACTORIES`, y se retorna la concatenación de los resultados

#### Scenario: Default n es 48
- **WHEN** se construye `DatasetSampler(repo)` sin pasar `n`
- **THEN** el sampler usa `n=48` en todas las invocaciones internas a `repository.muestrear_fuente`

#### Scenario: Fuentes chicas se registran como info
- **WHEN** una o más fuentes retornan menos de `n` artículos (incluido 0)
- **THEN** `SampleResult.fuentes_chicas` incluye los nombres de esas fuentes
- **AND** los `FuenteStats` correspondientes tienen `todas=True`
- **AND** `SampleResult` no expone ningún campo llamado `warnings`

#### Scenario: Smoke test sobre corpus realista
- **WHEN** el repository contiene 1558 artículos distribuidos como `todojujuy=595, somosjujuy=337, jujuyaldia=193, pregon=167, eltribuno=77, jujuyalmomento=64, quepasajujuy=63, elsubmarino=32, portaldelnorte=17, jujuynoticias=13` y se llama `sampler.sample()` con `n=48`
- **THEN** el total de artículos retornados está entre 390 y 410
- **AND** `SampleResult.fuentes_chicas` es exactamente `["elsubmarino", "portaldelnorte", "jujuynoticias"]` (en cualquier orden)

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
