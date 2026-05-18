## ADDED Requirements

### Requirement: NoticiaRepository expone conteo por fuente
`NoticiaRepository` SHALL exponer un método `contar_por_fuente(fuente: str) -> int` que retorne el total de artículos almacenados para esa fuente.

#### Scenario: Fuente con artículos
- **WHEN** la fuente tiene N artículos en la BD y se llama `repository.contar_por_fuente(fuente)`
- **THEN** se retorna N

#### Scenario: Fuente sin artículos
- **WHEN** la fuente no tiene ningún artículo en la BD
- **THEN** se retorna `0` sin levantar excepción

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

## MODIFIED Requirements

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

#### Scenario: Reproducibilidad con mismo seed
- **WHEN** se llama `sampler.sample()` dos veces con el mismo seed contra el mismo estado de BD
- **THEN** ambas llamadas retornan exactamente el mismo conjunto de artículos (mismos IDs en el mismo orden)

#### Scenario: Seeds distintos producen resultados distintos
- **WHEN** se llama `sampler.sample()` con seed=42 y luego con seed=99
- **THEN** los conjuntos de artículos resultantes difieren

#### Scenario: Filtro por fuente
- **WHEN** se llama `sampler.sample(fuente="eltribuno")`
- **THEN** solo se invoca `repository.muestrear_fuente("eltribuno", ...)` y todos los artículos retornados tienen `fuente == "eltribuno"`

#### Scenario: Smoke test sobre corpus realista
- **WHEN** el repository contiene 1558 artículos distribuidos como `todojujuy=595, somosjujuy=337, jujuyaldia=193, pregon=167, eltribuno=77, jujuyalmomento=64, quepasajujuy=63, elsubmarino=32, portaldelnorte=17, jujuynoticias=13` y se llama `sampler.sample()` con `n=48`
- **THEN** el total de artículos retornados está entre 390 y 410
- **AND** `SampleResult.fuentes_chicas` es exactamente `["elsubmarino", "portaldelnorte", "jujuynoticias"]` (en cualquier orden)
