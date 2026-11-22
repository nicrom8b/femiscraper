## 1. Fragmentación y limpieza

- [x] 1.1 Crear `femiscraper/embeddings/fragmentos.py` con `texto_para_indexar(noticia)` y sus tres reglas (pie de WhatsApp de Todo Jujuy, «Temas relacionados» de Somos Jujuy, oraciones repetidas)
- [x] 1.2 Tests de `texto_para_indexar` con notas reales de cada fuente guardadas como fixtures (una de Todo Jujuy con pie, una de Somos Jujuy con repetición, una de otra fuente que no debe cambiar)
- [x] 1.3 Agregar `tokenizador` a `Embedder` (`codificar`/`decodificar`): tokenizador del modelo en `LocalEmbedder`, aproximación por palabras en `VoyageEmbedder`, `OpenAIEmbedder` y `FakeEmbedder`
- [x] 1.4 Implementar `fragmentar(texto, tokenizador, ventana=440, paso=220)`; el último fragmento llega al final del texto
- [x] 1.5 Implementar `texto_de_fragmento(titulo, fragmento, tokenizador)` con el título limitado a 48 tokens
- [x] 1.6 Tests de `fragmentar` y `texto_de_fragmento`: cobertura completa de tokens, tamaño máximo, texto corto, texto vacío, título largo
- [x] 1.7 Test con el tokenizador real de e5 (marcado como lento): ningún texto de fragmento con `"passage: "` supera los 512 tokens

## 2. Almacenamiento

- [x] 2.1 Agregar el modelo `NoticiaFragmento` en `femiscraper/storage/models.py` con la relación desde `Noticia`
- [x] 2.2 Escribir la migración `0009_noticia_fragmentos.py` (tabla, restricción única, índice HNSW; `downgrade` que la elimina) y probar `upgrade`/`downgrade` en la base de desarrollo
- [x] 2.3 Agregar `FRAGMENTOS_ACTIVOS: bool = False` y `EMBEDDING_THREADS: int = 2` a `femiscraper/config.py`
- [x] 2.4 Implementar `NoticiaRepository.guardar_fragmentos(id, fragmentos, model)` con validación de dimensión y reemplazo completo
- [x] 2.5 Implementar `quitar_del_indice(id)` y usarlo en `persistir_extraccion` (`no_aplica`) y en todo otro lugar que hoy pone `embedding = None`
- [x] 2.6 Cambiar `pendientes_de_embedding` a `embedding_at IS NULL` y agregar el parámetro `reindexar`
- [x] 2.7 Tests de repositorio para 2.4, 2.5 y 2.6

## 3. Pipeline de indexado

- [x] 3.1 Reescribir `EmbeddingPipeline._flush` para limpiar, fragmentar, embeber los fragmentos del lote en una sola llamada al embedder y persistir por nota en transacción anidada
- [x] 3.2 Agregar `fragmentos` a `PipelineStats` y el parámetro `reindexar` a `run`
- [x] 3.3 Actualizar los tests de la pipeline (pendientes, idempotencia, lotes, falla individual, dim mismatch) y agregar los de nota larga, nota corta, nota sin texto y atomicidad

## 4. Búsqueda

- [x] 4.1 Implementar en `buscar_por_similitud` la rama de fragmentos: sobre-muestreo `top_k × 4` (mínimo 40), agrupación por nota con la menor distancia, reintento duplicando el límite hasta completar `top_k` o agotar los fragmentos, `SET LOCAL hnsw.iterative_scan = relaxed_order`
- [x] 4.2 Mantener la rama anterior bajo `FRAGMENTOS_ACTIVOS=False`
- [x] 4.3 Tests: una nota no se repite, distancia del mejor fragmento, coincidencia en el último fragmento, filtro selectivo devuelve `top_k`, menos notas que `top_k`, flag desactivado
- [x] 4.4 Verificar que `Retriever`, el CLI `search` y el servidor MCP funcionan sin cambios y que ningún consumidor aplica un umbral sobre `distancia`

## 5. CLI

- [x] 5.1 Agregar `--reindexar` y `--threads` a `embed`; aplicar el límite de hilos al construir `LocalEmbedder` (`torch.set_num_threads`)
- [x] 5.2 Hacer que `--dry-run` respete `--reindexar` y que el resumen imprima la cantidad de fragmentos
- [x] 5.3 Pasar `EMBEDDING_THREADS` a la etapa `embed` de `ingest`
- [x] 5.4 Tests del CLI para los flags nuevos

## 6. Evaluación

- [x] 6.1 Agregar a `scripts/evaluar_retrieval.py` los sistemas «e5 fragmentado + título» con y sin limpieza, importando `fragmentar` y `texto_para_indexar` del paquete
- [x] 6.2 Correr la evaluación en la Mac sobre el corpus congelado (`fecha_scraping < 2026-07-11`) y guardar el resultado en `docs/eval_retrieval_resultados_<fecha>.json`
- [x] 6.3 Comprobar el criterio de despliegue: MRR y nDCG@5 por encima de producción (0,558 y 0,474) y no inferiores a «truncado + título» (0,629 y 0,519) según el bootstrap pareado
- [x] 6.4 Documentar en `docs/eval_retrieval.md` la comparación completa del 2026-11-14 (incluido bge-m3 como trabajo futuro) y sus limitaciones (23 consultas, pooling)

## 7. Despliegue y reindexado

- [x] 7.1 Desplegar el código en el servidor con `FRAGMENTOS_ACTIVOS=false` y aplicar la migración `0009`
- [x] 7.2 Hacer backup con `scripts/backup_db.sh`
- [x] 7.3 Reindexar desde la Mac por túnel SSH (`ssh -L 5433:127.0.0.1:5432 mordor`) con `embed --reindexar`; no correr el reindexado en el servidor
- [x] 7.4 Verificar en la base: toda nota con `embedding_at` tiene al menos un fragmento, ningún fragmento huérfano, cantidad total de fragmentos coherente con lo esperado (resultado: 6.034 fragmentos de 2.492 notas)
- [x] 7.5 Activar `FRAGMENTOS_ACTIVOS=true`, reiniciar el MCP y el scheduler, y hacer la prueba de humo con `search` y con una consulta al chatbot
- [x] 7.6 Confirmar que la ingesta programada funciona con la imagen nueva y sin carga anormal en el servidor. Verificado el 2026-11-14 a las 14:55 lanzando a mano el mismo `ingest-job` del scheduler: `TOTAL: ok` en 91 s (3 notas nuevas, las 3 irrelevantes, 0 a indexar), carga máxima 0,36 y 48 °C. Como no entró ninguna nota relevante, el indexado en el servidor se comprobó aparte, en solo lectura: el código desplegado, con 2 hilos, recalcula fragmentos y vectores idénticos a los guardados (4 notas de 4 fuentes, coseno 1,000000). Después se ejercitó el flujo real en el servidor: se dejó pendiente una nota relevante (id 74631, `embedding_at = NULL`) y la etapa `embed` de la imagen `ingest-job` la indexó (1 procesada, 4 fragmentos, 0 fallidas, 2,2 s): fragmentos reescritos con el mismo texto, `embedding_at` actualizado, total sin cambios (6.034) y Postgres sin recrear
- [x] 7.7 Observar una corrida de ingesta por el camino del scheduler con una nota relevante nueva: resumen `TOTAL: ok`, nota con fragmentos y Postgres sin recrear. Verificado el 2026-11-14 a las 19:13: el `ingest-job` se lanzó a mano desde dentro del contenedor `femiscraper-scheduler-1`, con el mismo comando del crontab. Resultado: `TOTAL: ok` en 116 s (scrape 1 guardada, classify 1 relevante, embed 1 embebida y 0 fallidas en 16 s, extraer 1 con UFEM). La nota nueva (id 75355, El Submarino) quedó con 2 fragmentos de 768 dimensiones, `embedding_at` cargado y `noticias.embedding` vacío; totales 6.036 fragmentos en 2.493 notas, 0 relevantes pendientes. Postgres no se recreó (mismo `StartedAt` de las 14:55), MCP sano, carga 0,34 y 42 °C. No se observó el disparo de crond de las 06:00: lo único que cambia respecto de esta corrida es quién ejecuta el comando. El disparo de crond quedó observado el 2026-11-15 a las 06:00: `TOTAL: ok` en 109 s (scrape 6 guardadas, classify 1 relevante, embed 1 embebida y 0 fallidas en 18 s, extraer 1 con UFEM, 0 errores). La nota nueva (id 75361, El Tribuno) quedó con 7 fragmentos, `embedding_at` cargado y `noticias.embedding` vacío; totales 6.043 fragmentos en 2.494 notas, 0 relevantes sin fragmentos. Servidor sin reinicios (arriba desde el 2026-11-14 10:20), carga 0,16, 41 °C, MCP sano

## 8. Documentación

- [x] 8.1 Actualizar `ARCHITECTURE.md` y `README.md` (índice por fragmentos, flag, reindexado)
- [x] 8.2 Actualizar la sección 4.3 del informe del TF y agregar la limitación correspondiente en el capítulo 6
- [x] 8.3 Abrir un cambio posterior para eliminar `noticias.embedding`, su índice HNSW y el flag `FRAGMENTOS_ACTIVOS` (propuesta abierta: `eliminar-embedding-por-nota`)
