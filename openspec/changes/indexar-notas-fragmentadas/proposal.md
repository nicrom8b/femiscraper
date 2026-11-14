## Why

El índice semántico pierde texto. `EmbeddingPipeline` embebe solo `contenido` y el modelo (`intfloat/multilingual-e5-base`) corta en silencio a 512 tokens: de las 2.490 notas indexadas, 1.646 (66,1 %) superan ese límite y en ellas se descarta una mediana del 38 % del texto. El título, que es la parte más informativa de una nota, tampoco entra al vector. Medido sobre el corpus congelado de evaluación (202 notas, 23 consultas), indexar la nota completa en fragmentos con el título antepuesto lleva el MRR de 0,558 a 0,669 y el nDCG@5 de 0,474 a 0,549 sin cambiar de modelo (cifras del índice desplegado; la exploración previa a la propuesta daba 0,648 y 0,532).

## What Changes

- Cada nota relevante se indexa completa: el texto se parte en fragmentos solapados (ventana de 440 tokens, paso de 220) y a cada fragmento se le antepone el título. Se guarda un vector por fragmento. Las notas que caben en una ventana producen un solo fragmento.
- Tabla nueva `noticia_fragmentos` (nota, orden, texto, vector, modelo) con índice HNSW, creada por migración Alembic.
- La búsqueda por similitud consulta los fragmentos y devuelve notas: cada nota aparece una sola vez, puntuada por su mejor fragmento. La firma de `buscar_por_similitud` y la respuesta del servidor MCP no cambian.
- Limpieza del texto antes de fragmentar: pie de «Canal de WhatsApp» de Todo Jujuy, bloques «Temas relacionados» y oraciones repetidas de Somos Jujuy. Se aplica solo al texto que se indexa; `noticias.contenido` no se modifica.
- `noticias.embedding` deja de escribirse y de usarse en la búsqueda. La columna se conserva en este cambio para poder volver atrás; `embedding_model` y `embedding_at` pasan a marcar «nota indexada».
- Comando `embed --reindexar` para regenerar los fragmentos de las notas ya indexadas, con límite de hilos de CPU.
- `scripts/evaluar_retrieval.py` evalúa el sistema fragmentado usando el mismo código de fragmentación que producción. El despliegue queda condicionado a repetir la evaluación.

## Capabilities

### New Capabilities
- `fragmentacion-notas`: limpieza del texto a indexar y partición de una nota en fragmentos solapados con el título antepuesto.

### Modified Capabilities
- `embedding-pipeline`: el pipeline persiste fragmentos con su vector en lugar de un vector por nota; cambia qué se considera «pendiente».
- `storage`: tabla `noticia_fragmentos`, operaciones del repositorio sobre fragmentos y búsqueda por similitud agrupada por nota.
- `cli`: `embed` gana `--reindexar` y `--threads`.

## Impact

- **Código**: `femiscraper/embeddings/pipeline.py`, `femiscraper/embeddings/local.py`, módulo nuevo `femiscraper/embeddings/fragmentos.py`, `femiscraper/storage/models.py`, `femiscraper/storage/repository.py` (`pendientes_de_embedding`, `buscar_por_similitud`, `persistir_extraccion`, `resetear_extraccion_llm`), `femiscraper/main.py`, `scripts/evaluar_retrieval.py`, migración `0009`.
- **Base de datos**: tabla e índice nuevos (6.034 vectores de 768 dimensiones para las 2.492 notas actuales, 2,4 por nota, 58 MB con índices). Sin cambios destructivos.
- **Servidor MCP y chatbot**: sin cambios de contrato. `distancia` pasa a ser la del mejor fragmento de la nota.
- **Operación**: hay que reindexar las 2.490 notas. El servidor se reinició el 2026-11-14 bajo una carga de 6 núcleos, así que el reindexado no se corre ahí con carga sostenida (ver design).
- **Informe del TF**: la sección 4.3 describe el índice como «una nota, un vector» y hay que actualizarla; la comparación de modelos de la sección 5.5 no cambia porque el modelo es el mismo.
