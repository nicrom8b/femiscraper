# Ingest Spec

## Purpose

Define el contrato de `IngestPipeline`, el orquestador que ejecuta secuencialmente los stages `scrape`, `classify` y `embed` como una única corrida de ingesta, con reintentos por stage, aborto en cascada ante fallo definitivo, un advisory lock de Postgres para evitar solapamiento entre corridas concurrentes, y un resumen estructurado con exit codes accionables para el subcomando `ingest` de la CLI.

## Requirements

### Requirement: Pipeline secuencial con aborto en cascada

El sistema SHALL ejecutar los stages `scrape`, `classify` y `embed` en ese orden estricto. Si un stage falla definitivamente (agotó reintentos), los stages siguientes SHALL NOT ejecutarse y el pipeline SHALL reportar el fallo identificando el stage.

#### Scenario: pipeline completo exitoso
- **WHEN** los tres stages terminan sin error
- **THEN** `IngestStats.ok` es `True` y contiene un `StageResult` por stage con counts y duración

#### Scenario: fallo en scrape aborta classify y embed
- **WHEN** el stage `scrape` agota sus reintentos
- **THEN** `classify` y `embed` no se invocan y `IngestStats.ok` es `False`

### Requirement: Retry con backoff exponencial por stage

Cada stage SHALL reintentarse hasta `retries` veces (default 1) ante `Exception`, esperando `backoff_base * 2^(n-1)` segundos antes del intento n+1. `KeyboardInterrupt` y `SystemExit` SHALL NOT reintentarse. La función de espera SHALL ser inyectable.

#### Scenario: reintento rescata un fallo transitorio
- **WHEN** un stage falla en el primer intento y el segundo termina OK
- **THEN** el pipeline continúa con el siguiente stage y `StageResult.intentos` es 2

#### Scenario: backoff exponencial
- **WHEN** un stage requiere 2 reintentos con `backoff_base=30`
- **THEN** las esperas son 30s y 60s en ese orden

### Requirement: Advisory lock anti-solapamiento

El pipeline SHALL adquirir `pg_try_advisory_lock` (session-level, key constante `INGEST_LOCK_KEY`) antes de ejecutar stages, en una conexión dedicada que vive lo que dura el pipeline. Si el lock está tomado, el pipeline SHALL terminar inmediatamente sin ejecutar ningún stage, marcando `skipped=True`, y esto SHALL considerarse resultado exitoso (exit 0). El lock se libera al cerrar la conexión.

#### Scenario: segunda ingesta simultánea hace skip limpio
- **WHEN** una ingesta está corriendo y se lanza una segunda
- **THEN** la segunda loguea que hay una ingesta en curso, no ejecuta stages y sale con código 0

#### Scenario: el lock se libera si el proceso muere
- **WHEN** el proceso de ingesta muere abruptamente
- **THEN** Postgres libera el lock al cerrarse la conexión y la siguiente ingesta puede adquirirlo

### Requirement: Resumen estructurado y exit codes

Al terminar, el pipeline SHALL imprimir un resumen con una línea por stage (estado, intentos, counts, duración) y una línea final `TOTAL:` con `ok` o `FALLO` y la duración total. El proceso SHALL salir con código 0 si el pipeline completó o hizo skip por lock, y 1 si un stage agotó reintentos.

#### Scenario: resumen tras corrida exitosa
- **WHEN** el pipeline completa los 3 stages
- **THEN** stdout contiene una línea por stage y una línea `TOTAL:` con `ok`

#### Scenario: exit code ante fallo definitivo
- **WHEN** un stage agota reintentos
- **THEN** el proceso sale con código 1 y la línea `TOTAL:` contiene `FALLO`
