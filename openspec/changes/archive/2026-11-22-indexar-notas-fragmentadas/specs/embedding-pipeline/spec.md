## MODIFIED Requirements

### Requirement: EmbeddingPipeline orquesta el embedding de noticias pendientes
El sistema SHALL implementar `EmbeddingPipeline` en `femiscraper/embeddings/pipeline.py`. La clase SHALL recibir un `Embedder`, un `NoticiaRepository` y un `batch_size: int = 32` por constructor. SHALL exponer `run(include_unclassified: bool = False, reindexar: bool = False) -> PipelineStats`.

Para cada nota pendiente la pipeline SHALL obtener el texto con `texto_para_indexar`, partirlo con `fragmentar`, embeber cada fragmento con el título antepuesto y persistir todos los fragmentos de la nota con sus vectores. Una nota está pendiente cuando su `clasificacion` es `relevante` (o `sin_clasificar` con `include_unclassified`) y `embedding_at IS NULL`. La pipeline SHALL NOT escribir `noticias.embedding`.

`PipelineStats` SHALL ser un dataclass con los campos `procesadas: int`, `fallidas: int`, `skipped: int`, `fragmentos: int`, `duracion_seg: float`, `modelo: str`. `procesadas` cuenta notas; `fragmentos` cuenta vectores persistidos. Una nota cuyo texto a indexar queda vacío SHALL contarse en `skipped` y no persistir fragmentos.

#### Scenario: Procesa solo noticias pendientes
- **WHEN** el repository tiene 100 noticias `relevante` con `embedding_at IS NULL`, 30 con `embedding_at IS NOT NULL`, 50 `irrelevante` sin indexar
- **AND** se ejecuta `pipeline.run()`
- **THEN** `stats.procesadas == 100`
- **AND** las 30 noticias previamente indexadas no se vuelven a procesar
- **AND** las 50 irrelevantes no se procesan

#### Scenario: include_unclassified agrega sin_clasificar
- **WHEN** el repository tiene 100 noticias `relevante` pendientes y 20 `sin_clasificar` pendientes
- **AND** se ejecuta `pipeline.run(include_unclassified=True)`
- **THEN** `stats.procesadas == 120`

#### Scenario: Idempotencia
- **WHEN** se ejecuta `pipeline.run()` por segunda vez sobre una BD sin noticias nuevas
- **THEN** `stats.procesadas == 0`
- **AND** ninguna fila se inserta en `noticia_fragmentos` ni se actualiza en `noticias`

#### Scenario: Embedding model y timestamp se persisten
- **WHEN** se ejecuta `pipeline.run()` con un `embedder` cuyo `name == "intfloat/multilingual-e5-base"`
- **THEN** cada noticia procesada queda con `embedding_model == "intfloat/multilingual-e5-base"`
- **AND** `embedding_at` es un timestamp posterior al inicio del run
- **AND** cada uno de sus fragmentos tiene `embedding_model == "intfloat/multilingual-e5-base"`

#### Scenario: Stats.modelo refleja el embedder usado
- **WHEN** se ejecuta `pipeline.run()` con un `embedder.name == "voyage-3"`
- **THEN** `stats.modelo == "voyage-3"`

#### Scenario: Nota larga se indexa completa
- **WHEN** una nota pendiente tiene 1.000 tokens tras la limpieza
- **AND** se ejecuta `pipeline.run()`
- **THEN** la nota queda con 4 fragmentos en `noticia_fragmentos`, con `orden` 0, 1, 2 y 3
- **AND** `stats.fragmentos == 4`
- **AND** `noticias.embedding` de esa nota no se modifica

#### Scenario: Nota corta produce un fragmento
- **WHEN** una nota pendiente tiene 200 tokens
- **THEN** queda con exactamente un fragmento

#### Scenario: Reindexar reprocesa las ya indexadas
- **WHEN** el repository tiene 30 noticias con `embedding_at IS NOT NULL`
- **AND** se ejecuta `pipeline.run(reindexar=True)`
- **THEN** `stats.procesadas == 30`
- **AND** los fragmentos anteriores de cada nota se reemplazan por los nuevos

#### Scenario: Nota sin texto indexable
- **WHEN** el texto a indexar de una nota pendiente queda vacío
- **THEN** `stats.skipped` aumenta en 1
- **AND** la nota no recibe fragmentos ni `embedding_at`

## ADDED Requirements

### Requirement: Los fragmentos de una nota se persisten de forma atómica
La pipeline SHALL persistir todos los fragmentos de una nota, junto con `embedding_model` y `embedding_at`, en una única transacción anidada. Si la persistencia de una nota falla, SHALL no quedar ningún fragmento nuevo de esa nota, incrementar `stats.fallidas` y continuar con la siguiente.

#### Scenario: Falla a mitad de una nota no deja fragmentos parciales
- **WHEN** la persistencia del segundo fragmento de una nota de 4 fragmentos falla
- **THEN** la nota queda sin fragmentos nuevos y con `embedding_at IS NULL`
- **AND** `stats.fallidas` aumenta en 1
- **AND** las demás notas del lote se procesan
