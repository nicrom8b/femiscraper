# CLI Spec

## Purpose

Define el contrato de la interfaz de línea de comandos de femiscraper (`python -m femiscraper.main`). Expone los comandos `scrape`, `stats`, `sample`, `embed` e `ingest` para operar sobre los scrapers, la base de datos y el pipeline de embeddings.

## Requirements

### Requirement: Comando scrape ejecuta uno o todos los scrapers
`python -m femiscraper.main scrape` SHALL aceptar `--fuente <id>` para ejecutar un scraper específico, o `--all` para ejecutar los 10 scrapers. La flag `--fuente` y `--all` son mutuamente excluyentes. Al menos una de las dos es obligatoria.

#### Scenario: Scrape de fuente única
- **WHEN** se ejecuta `python -m femiscraper.main scrape --fuente somosjujuy`
- **THEN** solo el scraper de `somosjujuy` se ejecuta, y al finalizar se imprime un resumen con `ScrapeStats` para esa fuente

#### Scenario: Scrape de todos los medios
- **WHEN** se ejecuta `python -m femiscraper.main scrape --all`
- **THEN** los 10 scrapers se ejecutan en secuencia, y al finalizar se imprime un resumen con `ScrapeStats` por fuente

#### Scenario: Segunda corrida detecta duplicados
- **WHEN** se ejecuta `scrape --fuente <id>` por segunda vez (mismos artículos ya en BD)
- **THEN** `stats.duplicadas > 0` y `stats.guardadas == 0`

#### Scenario: Fuente desconocida reporta error
- **WHEN** se ejecuta `python -m femiscraper.main scrape --fuente fuenteInexistente`
- **THEN** el CLI imprime un mensaje de error indicando las fuentes válidas y termina con código de salida no-cero

### Requirement: Comando stats muestra totales del repositorio
`python -m femiscraper.main stats` SHALL conectarse a la base de datos y mostrar por fuente: cantidad total de noticias, fecha más antigua y fecha más reciente.

#### Scenario: Stats con datos en la BD
- **WHEN** la base de datos contiene noticias y se ejecuta `python -m femiscraper.main stats`
- **THEN** el CLI imprime una tabla con columnas fuente, total, oldest, newest ordenada por total descendente

#### Scenario: Stats con BD vacía
- **WHEN** la base de datos no contiene noticias
- **THEN** el CLI imprime un mensaje indicando que no hay noticias registradas

### Requirement: Comando sample exporta muestra para etiquetado
`python -m femiscraper.main sample` SHALL aceptar `--n` (default **48**), `--output` (default `dataset_labels.csv`), `--seed` (default 42) y `--fuente` (opcional), invocar `DatasetSampler` y escribir el CSV de salida. Al finalizar SHALL imprimir un resumen con el total de artículos por fuente y la ruta del archivo generado.

Las fuentes donde se tomaron todos los artículos disponibles (i.e. `disponibles < n`) SHALL imprimirse con el sufijo literal `"(todas las disponibles)"` en la línea correspondiente del resumen. SHALL NO usarse el símbolo `⚠` ni el término "warning" en el output para este caso.

El resumen SHALL incluir una línea final con la forma `"Fuentes chicas (< <n> disponibles): <lista separada por coma>"` cuando haya al menos una fuente chica.

#### Scenario: Sample básico con defaults
- **WHEN** se ejecuta `python -m femiscraper.main sample`
- **THEN** se genera `dataset_labels.csv` con hasta 48 artículos por fuente y seed=42, y se imprime el resumen con totales por fuente

#### Scenario: Sample con parámetros personalizados
- **WHEN** se ejecuta `python -m femiscraper.main sample --n 60 --output etiquetado_v1.csv --seed 99`
- **THEN** se genera `etiquetado_v1.csv` con hasta 60 artículos por fuente usando seed=99

#### Scenario: Sample filtrado por fuente
- **WHEN** se ejecuta `python -m femiscraper.main sample --fuente eltribuno`
- **THEN** el CSV contiene solo artículos de `eltribuno`

#### Scenario: Fuente chica se reporta como info
- **WHEN** una fuente tiene `disponibles < n` (ej. `elsubmarino=32` con `n=48`)
- **THEN** la línea correspondiente del resumen termina con `"(todas las disponibles)"` y NO con `⚠`
- **AND** el resumen incluye una línea `"Fuentes chicas (< 48 disponibles): elsubmarino, ..."` al final

#### Scenario: Sin fuentes chicas no se imprime la línea final
- **WHEN** todas las fuentes tienen `disponibles >= n`
- **THEN** el resumen NO incluye la línea `"Fuentes chicas (...)"`.

#### Scenario: Fuente desconocida reporta error
- **WHEN** se ejecuta `python -m femiscraper.main sample --fuente fuenteInexistente`
- **THEN** el CLI imprime un mensaje de error indicando las fuentes válidas (las de `_SCRAPER_FACTORIES`) y termina con código de salida no-cero
- **AND** no se crea ningún archivo CSV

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

### Requirement: Error accionable ante dependencias ML faltantes

Cuando un subcomando que requiere embeddings (`embed`, `search`, `mcp-serve`) se ejecuta en un entorno donde el extra `ml` no está instalado, la CLI SHALL terminar con exit code no-cero e imprimir en stderr un mensaje que incluya la instrucción de instalación `uv sync --extra ml`. La CLI SHALL NOT propagar el `ImportError` crudo al usuario.

#### Scenario: embed sin extra ml instalado
- **WHEN** se ejecuta `femiscraper embed` en un entorno sin `sentence-transformers`
- **THEN** el proceso sale con código no-cero y stderr contiene "uv sync --extra ml"

#### Scenario: los subcomandos batch no requieren el extra
- **WHEN** se ejecuta `femiscraper scrape --help` o `femiscraper classify --dry-run` en un entorno sin `sentence-transformers`
- **THEN** el comando funciona normalmente sin mencionar dependencias ML

### Requirement: Subcomando mcp-serve arranca el server FastMCP

El sistema SHALL agregar un subcomando `mcp-serve` a la CLI `femiscraper` que arranque el app ASGI definido en `femiscraper.mcp_server.server:app` vía uvicorn. SHALL aceptar los flags:

- `--host` (default: `settings.MCP_HOST`)
- `--port` (default: `settings.MCP_PORT`, tipo int)
- `--model` (default: `settings.EMBEDDING_MODEL`, valida contra `_EMBEDDER_FACTORIES`)

SHALL configurar el embedder model en el entorno antes de importar la app si `--model` está presente, para que el lifespan lo lea. SHALL invocar `uvicorn.run(app, host=..., port=..., lifespan="on")` y bloquear hasta SIGINT/SIGTERM.

#### Scenario: mcp-serve --help imprime las opciones esperadas
- **WHEN** se ejecuta `femiscraper mcp-serve --help`
- **THEN** la salida menciona `--host`, `--port` y `--model`

#### Scenario: mcp-serve usa defaults de Settings si no se pasan flags
- **WHEN** se ejecuta `femiscraper mcp-serve` (con uvicorn mockeado)
- **THEN** `uvicorn.run` recibe `host=settings.MCP_HOST` y `port=settings.MCP_PORT`

#### Scenario: --model inválido falla antes de arrancar el server
- **WHEN** se ejecuta `femiscraper mcp-serve --model inexistente`
- **THEN** el proceso imprime "Modelo desconocido" en stderr y sale con código no-cero sin invocar `uvicorn.run`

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

### Requirement: El subcomando train mantiene la capa 1

El subcomando `train` SHALL conservar su comportamiento actual (clasificador binario, `models/classifier.joblib`). La capa 2 ya no se entrena con el trainer de capa 1 (resultado negativo 2026-08-25); la extracción corre vía LLM con el subcomando `extraer`.

#### Scenario: train sin cambios
- **WHEN** se invoca `train` como antes
- **THEN** el comportamiento es idéntico al actual (binario)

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

### Requirement: El subcomando ingest orquesta la capa 2

El subcomando `ingest` SHALL incluir la extracción de la capa 2 (`extraer`) como
último stage del pipeline, sobre las noticias relevantes sin `tipo_caso`. SHALL
degradar graceful: si no hay `OPENCODE_GO_API_KEY` configurada, el stage reporta
`skipped_sin_key` y la ingesta continúa (el RAG no depende de `tipo_caso`).

#### Scenario: ingest con key presente
- **WHEN** se corre `ingest` con `OPENCODE_GO_API_KEY` configurada y hay relevantes sin `tipo_caso` nuevas
- **THEN** el resumen incluye el stage `extraer` con `total`, `abstenciones`, `errores_llm` y `con_ufem`

#### Scenario: ingest sin key degrada sin fallar
- **WHEN** se corre `ingest` sin `OPENCODE_GO_API_KEY`
- **THEN** el stage `extraer` reporta `skipped_sin_key` y la ingesta termina `ok`
