## MODIFIED Requirements

### Requirement: Comando embed genera embeddings de noticias pendientes
`python -m femiscraper.main embed` SHALL aceptar los flags `--model`, `--batch-size` (default 32), `--include-unclassified`, `--dry-run`, `--reindexar`, `--threads` y `--ruta-modelo`. SHALL seleccionar un `Embedder` concreto según `--model` (o `settings.EMBEDDING_MODEL` si no se pasa el flag), construir una `EmbeddingPipeline` y ejecutarla. Al finalizar SHALL imprimir un resumen con los campos de `PipelineStats`, incluida la cantidad de fragmentos.

`--reindexar` SHALL regenerar los fragmentos de todas las notas del alcance, estén o no indexadas. `--threads N` SHALL limitar a `N` los hilos de CPU usados por el modelo local; sin el flag SHALL usarse `settings.EMBEDDING_THREADS` (default 2). `--ruta-modelo DIR` SHALL cargar los pesos del modelo local desde `DIR` sin cambiar el nombre de modelo que se registra en la base.

Los modelos soportados SHALL incluir:
- `intfloat/multilingual-e5-base` (LocalEmbedder, dim 768, prefijos passage/query)
- `sentence-transformers/paraphrase-multilingual-mpnet-base-v2` (LocalEmbedder, dim 768)
- `hiiamsid/sentence_similarity_spanish_es` (LocalEmbedder, dim 768)
- `voyage-3` (VoyageEmbedder, dim 1024)
- `text-embedding-3-small` (OpenAIEmbedder, dim 1536)

Un `--model` o `settings.EMBEDDING_MODEL` que no esté en la lista SHALL producir error a stderr listando los soportados y terminar con código de salida no-cero.

#### Scenario: Comando embed básico
- **WHEN** se ejecuta `python -m femiscraper.main embed` con `settings.EMBEDDING_MODEL="intfloat/multilingual-e5-base"`
- **THEN** se construye `LocalEmbedder("intfloat/multilingual-e5-base", dim=768, passage_prefix="passage: ", query_prefix="query: ")`
- **AND** se ejecuta la pipeline y se imprime el resumen

#### Scenario: Override de modelo via --model
- **WHEN** se ejecuta `python -m femiscraper.main embed --model voyage-3`
- **THEN** se construye `VoyageEmbedder("voyage-3")` ignorando `settings.EMBEDDING_MODEL`

#### Scenario: Modelo desconocido reporta error
- **WHEN** se ejecuta `python -m femiscraper.main embed --model modelo-inexistente`
- **THEN** el CLI imprime a stderr un mensaje listando los modelos soportados
- **AND** termina con código de salida no-cero
- **AND** ningún UPDATE se ejecuta sobre la tabla

#### Scenario: --dry-run cuenta sin generar
- **WHEN** se ejecuta `python -m femiscraper.main embed --dry-run`
- **THEN** el CLI imprime el conteo de noticias pendientes
- **AND** termina con código de salida cero
- **AND** ningún embedder se construye ni se invoca
- **AND** ningún UPDATE se ejecuta sobre la tabla

#### Scenario: --include-unclassified afecta el conteo
- **WHEN** se ejecuta `python -m femiscraper.main embed --dry-run --include-unclassified`
- **THEN** el conteo impreso es mayor o igual al del run sin la flag (incluye `sin_clasificar`)

#### Scenario: --batch-size se propaga a la pipeline
- **WHEN** se ejecuta `python -m femiscraper.main embed --batch-size 64`
- **THEN** la `EmbeddingPipeline` se construye con `batch_size=64`

#### Scenario: Dim mismatch reporta error sin gastar APIs
- **WHEN** `settings.EMBEDDING_DIM=768` y se ejecuta `python -m femiscraper.main embed --model voyage-3` (dim 1024)
- **THEN** el CLI imprime un mensaje claro sobre el mismatch
- **AND** termina con código de salida no-cero
- **AND** el SDK de Voyage no se invoca

#### Scenario: --reindexar con --dry-run cuenta todas las notas del alcance
- **WHEN** hay 2.490 notas `relevante` indexadas y 0 pendientes
- **AND** se ejecuta `python -m femiscraper.main embed --reindexar --dry-run`
- **THEN** el CLI imprime 2490 y no modifica la base

#### Scenario: --reindexar regenera fragmentos
- **WHEN** se ejecuta `python -m femiscraper.main embed --reindexar`
- **THEN** la pipeline se ejecuta con `reindexar=True`
- **AND** el resumen informa notas procesadas y fragmentos generados

#### Scenario: --threads limita los hilos del modelo
- **WHEN** se ejecuta `python -m femiscraper.main embed --threads 2`
- **THEN** el modelo local corre con a lo sumo 2 hilos de CPU

#### Scenario: --ruta-modelo no cambia el nombre registrado
- **WHEN** se ejecuta `python -m femiscraper.main embed --ruta-modelo /tmp/multilingual-e5-base`
- **THEN** los pesos se cargan desde `/tmp/multilingual-e5-base`
- **AND** las notas procesadas quedan con `embedding_model == "intfloat/multilingual-e5-base"`
