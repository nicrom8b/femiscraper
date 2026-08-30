## ADDED Requirements

### Requirement: Subcomando extraer procesa noticias con LLM

La CLI SHALL agregar un subcomando `extraer` que extraiga `tipo_caso` y campos UFEM con el LLM sobre noticias `relevante`. SHALL aceptar los flags:
- `--model` (default: `settings.LLM_MODEL`) — modelo LLM
- `--umbral` (default: `UMBRAL_CONFIANZA_TIPO_CASO`) — umbral de confianza para abstención
- `--batch-size` — tamaño de lote (concurrencia)
- `--limit` — número máximo de noticias a procesar
- `--dry-run` — cuenta e informa qué se procesaría sin escribir
- `--force` — permite sobrescribir noticias ya sub-clasificadas (incluidas las manuales)
- `--con-solo-ufem` (pendiente de definición) — no

#### Scenario: extraer --help lista los flags
- **WHEN** se ejecuta `femiscraper extraer --help`
- **THEN** la salida menciona `--model`, `--umbral`, `--limit`, `--dry-run` y `--force`

#### Scenario: resumen con abstenciones y UFEM
- **WHEN** termina una corrida
- **THEN** stdout muestra total procesado, count por `tipo_caso` asignado, count de abstenciones (`requiere_revision`) y count de noticias con campos UFEM extraídos

#### Scenario: dry-run no escribe
- **WHEN** se ejecuta con `--dry-run`
- **THEN** no se modifica ninguna fila y se informa la distribución esperada

#### Scenario: fuerza de sobrescritura
- **WHEN** se ejecuta con `--force`
- **THEN** se reescriben noticias ya sub-clasificadas (manuales incluidas); sin el flag NO

## MODIFIED Requirements

### Requirement: El subcomando train mantiene la capa 1

El subcomando `train` SHALL conservar su comportamiento actual (clasificador binario, `models/classifier.joblib`). La capa 2 ya no se entrena con el trainer de capa 1 (resultado negativo 2026-08-25); la extracción corre vía LLM con el subcomando `extraer`.

#### Scenario: train sin cambios
- **WHEN** se invoca `train` como antes
- **THEN** el comportamiento es idéntico al actual (binario)