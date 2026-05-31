## ADDED Requirements

### Requirement: Comando search busca noticias por similitud semántica
`python -m femiscraper.main search <query>` SHALL aceptar los flags `--top-k` (int, default 5), `--fuente` (repetible, append), `--clasificacion` (repetible, append), `--fecha-desde` (YYYY-MM-DD), `--fecha-hasta` (YYYY-MM-DD), `--model` (override de embedder), `--output` (`json` | `text`, default `json`). SHALL construir un `Retriever` mediante `_build_retriever(model, top_k)`, llamar `retrieve(query, filtros)` y escribir el resultado a stdout.

Un query vacío o sólo whitespace SHALL terminar con código de salida no-cero y mensaje a stderr. Un `--top-k <= 0` o `> 100` SHALL terminar con código no-cero. Un modelo desconocido SHALL terminar con código no-cero listando los modelos soportados.

#### Scenario: output json válido
- **WHEN** se ejecuta `search "femicidio"` con mocks
- **THEN** stdout es JSON parseable con campos `query`, `embedder_model`, `duracion_ms`, `docs`
- **AND** `docs[*]` tienen `rank`, `id`, `titulo`, `fuente`, `fecha`, `url`, `distancia`, `contenido`

#### Scenario: output text imprime títulos y distancias
- **WHEN** se ejecuta `search "femicidio" --output text`
- **THEN** stdout contiene los títulos y distancias formateadas en texto legible

#### Scenario: filtros se propagan al Retriever
- **WHEN** se ejecuta `search "x" --fuente pregon --clasificacion femicidio --fecha-desde 2025-01-01`
- **THEN** el `RAGFilters` construido tiene `fuente=["pregon"]`, `clasificacion=["femicidio"]`, `fecha_desde=date(2025, 1, 1)`

#### Scenario: query vacío sale código no-cero
- **WHEN** se ejecuta `search ""`
- **THEN** proceso termina con código != 0

#### Scenario: top-k inválido sale código no-cero
- **WHEN** se ejecuta `search "x" --top-k 0`
- **THEN** proceso termina con código != 0
