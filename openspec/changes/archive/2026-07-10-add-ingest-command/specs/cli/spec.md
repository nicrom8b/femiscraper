## ADDED Requirements

### Requirement: Subcomando ingest orquesta el pipeline completo

La CLI SHALL agregar un subcomando `ingest` que ejecute el pipeline scrape → classify → embed vía `IngestPipeline`. SHALL aceptar los flags:

- `--retries` (default: 1) — reintentos por stage
- `--backoff-base` (default: 30.0, segundos) — base del backoff exponencial
- `--model` (default: `settings.EMBEDDING_MODEL`) — embedder para el stage embed
- `--batch-size` (default: el mismo de `classify`) — tamaño de batch del stage classify
- `--classifier-model` (default: `models/classifier.joblib`) — modelo del clasificador

#### Scenario: ingest --help lista los flags
- **WHEN** se ejecuta `femiscraper ingest --help`
- **THEN** la salida menciona `--retries`, `--backoff-base`, `--model`, `--batch-size` y `--classifier-model`

#### Scenario: exit code 0 en corrida exitosa o skip por lock
- **WHEN** el pipeline completa OK, o hace skip porque otra ingesta tiene el lock
- **THEN** el proceso sale con código 0

#### Scenario: exit code 1 ante stage agotado
- **WHEN** un stage agota sus reintentos
- **THEN** el proceso sale con código 1
