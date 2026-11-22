## Context

Hoy `EmbeddingPipeline` manda `noticia.contenido` al embedder y guarda un vector en `noticias.embedding`. `LocalEmbedder` no controla el largo: `sentence-transformers` trunca a `max_seq_length = 512` sin avisar. La búsqueda (`NoticiaRepository.buscar_por_similitud`) ordena `noticias` por distancia coseno sobre un índice HNSW (m=16, ef_construction=64) y aplica los filtros en la misma consulta.

Mediciones del 2026-11-14 sobre la base de producción (2.490 notas indexadas):

- 66,1 % supera los 512 tokens; por fuente: Todo Jujuy 83 %, Somos Jujuy 80 %, Jujuy al Momento 73 %.
- En las notas truncadas se pierde una mediana del 38 % del texto.
- Las 655 notas de Todo Jujuy terminan con el aviso del canal de WhatsApp; Somos Jujuy repite texto y agrega bloques «Temas relacionados» (la nota más larga tiene 68.680 tokens). En el 16,7 % de las notas más del 30 % del texto es relleno.

Evaluación sobre el corpus congelado (202 notas, 23 consultas, misma metodología que `docs/eval_retrieval.md`):

| Sistema | MRR | P@5 | R@5 | nDCG@5 |
|---|---|---|---|---|
| e5 truncado (producción) | 0,558 | 0,296 | 0,422 | 0,474 |
| e5 truncado + título | 0,629 | 0,313 | 0,444 | 0,519 |
| e5 fragmentado + título | 0,648 | 0,330 | 0,469 | 0,532 |
| bge-m3 nota completa + título | 0,691 | 0,452 | 0,512 | 0,635 |

La diferencia entre «truncado + título» y «fragmentado + título» no es significativa (MRR +0,019, p = 0,65). Se elige fragmentar por el criterio de no descartar texto al indexar, no por una ganancia medible de ranking.

Restricciones: el servidor (i7-4790K, sin GPU) se reinició solo el 2026-11-14 con una carga de 6 núcleos durante 5 minutos; aloja otros servicios. pgvector es 0.8.2. Postgres publica el puerto en `127.0.0.1:5432` del servidor.

## Goals / Non-Goals

**Goals:**
- Que todo el texto de una nota relevante quede representado en el índice, con el título en cada vector.
- Mantener el contrato de búsqueda: entra una consulta, salen notas (una vez cada una) con una distancia.
- No indexar relleno conocido de las fuentes.
- Poder volver al índice anterior sin restaurar un backup.
- Reindexar sin carga sostenida de CPU en el servidor.

**Non-Goals:**
- Cambiar de modelo de embeddings. bge-m3 rinde mejor en la evaluación, pero triplica el costo de indexado, cambia la dimensión a 1.024 y obliga a rehacer la comparación de modelos del informe. Queda como trabajo futuro.
- Devolver el fragmento que coincidió al MCP o al chatbot (siguen recibiendo la nota completa).
- Búsqueda híbrida con BM25: no mejoró el nDCG en la evaluación.
- Corregir en los scrapers las palabras pegadas donde había negritas o enlaces, y reescribir `noticias.contenido`. Son cambios aparte.
- Eliminar la columna `noticias.embedding` (se hace en un cambio posterior, cuando el índice nuevo esté validado).

## Decisions

### 1. Fragmentos por ventana de tokens, con el tokenizador del modelo

Ventana de 440 tokens del cuerpo, paso de 220 (cada ventana se solapa a la mitad con la anterior), medidos con el tokenizador del propio modelo. A cada fragmento se le antepone `"{titulo}. "` y el embedder agrega `"passage: "`. Con el título limitado a 48 tokens el fragmento más largo del corpus indexado tuvo 489 tokens, debajo de los 512.

La propuesta original usaba paso de 360 con el último fragmento alineado al final. Al evaluar el código real ese detalle dio MRR 0,609, por debajo de lo medido antes (0,648, que correspondía a un último fragmento «de resto»). Se compararon 14 variantes sobre el corpus congelado (ventana/paso 440/360, 440/220 y 256/128; último fragmento alineado o de resto; con y sin limpieza): todas superan a producción (MRR 0,587 a 0,669 contra 0,558; nDCG@5 0,488 a 0,562 contra 0,474) y las diferencias entre ellas están dentro del ruido de 23 consultas. Se eligió 440/220 con último fragmento de resto porque el paso de media ventana fue igual o mejor que 360 en nDCG@5 en las cuatro combinaciones y garantiza que todo pasaje de hasta 220 tokens quede entero en algún fragmento. Con limpieza da MRR 0,669 y nDCG@5 0,549. Al haber sido elegida entre variantes sobre las mismas consultas, esa cifra es optimista.

- El título se limita a 48 tokens para garantizar el margen; si es más largo se corta.
- Las ventanas avanzan de a 220 tokens hasta que una alcanza el final. El último fragmento siempre aporta más de 220 tokens nuevos, así que no queda un resto mínimo ni un fragmento redundante.
- Una nota que cabe en una ventana produce un único fragmento con el cuerpo completo.
- Alternativa descartada, partir por párrafos u oraciones: `clean_text` colapsa los saltos de línea, así que el contenido guardado no conserva párrafos, y las oraciones de estas fuentes son muy desparejas.
- Alternativa descartada, ventanas por cantidad de palabras: no garantiza quedar bajo 512 tokens.

`LocalEmbedder` expone el tokenizador (`contar`/`tokenizar`). Los embedders por API (`voyage-3`, `text-embedding-3-small`) tienen ventanas de miles de tokens y no exponen tokenizador local: para ellos el fragmentador usa una aproximación por palabras con la misma interfaz. Solo e5 está en producción.

### 2. Limpieza al indexar, sin tocar `contenido`

Una función pura `texto_para_indexar(noticia)` aplica reglas por fuente antes de fragmentar: corta el pie de WhatsApp de Todo Jujuy, quita los bloques «Temas relacionados» y elimina oraciones repetidas (25 caracteres normalizados o más, conserva la primera aparición). `noticias.contenido` queda intacto porque de él dependen el clasificador, la extracción con LLM, el hash de duplicados y lo que lee el chatbot.

- Alternativa descartada, limpiar en el scraper y migrar `contenido`: es lo correcto a largo plazo, pero cambia los datos con los que se entrenó y evaluó el clasificador. Va en otro cambio.
- La deduplicación de oraciones es general (no depende de la fuente); las otras dos reglas se activan por `fuente`.

### 3. Tabla `noticia_fragmentos`

```
noticia_fragmentos(
  id            bigserial PK,
  noticia_id    integer NOT NULL REFERENCES noticias(id) ON DELETE CASCADE,
  orden         smallint NOT NULL,
  texto         text NOT NULL,          -- fragmento sin título ni prefijo
  embedding     vector(768) NOT NULL,
  embedding_model varchar(100) NOT NULL,
  UNIQUE (noticia_id, orden)
)
índice HNSW (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)
```

Guardar `texto` permite auditar qué se indexó y recalcular vectores sin volver a fragmentar. Los fragmentos de una nota se reemplazan todos juntos en una transacción (borrar e insertar), nunca de a uno.

- Alternativa descartada, columna `vector[]` en `noticias`: pgvector no indexa arreglos de vectores.

### 4. Estado «indexada» en `noticias.embedding_at`

Hoy «pendiente» es `embedding IS NULL` e «indexada» es `embedding IS NOT NULL`. Con fragmentos:

- Pendiente: nota `relevante` (o `sin_clasificar` con la opción) con `embedding_at IS NULL`.
- Al guardar los fragmentos se escriben `embedding_model` y `embedding_at` en la nota, en la misma transacción.
- `noticias.embedding` no se vuelve a escribir. Los vectores viejos quedan como están hasta el cambio que elimine la columna.
- `persistir_extraccion` con `no_aplica` y cualquier otro camino que hoy pone `embedding = NULL` borra además los fragmentos y limpia `embedding_at`.

Se usa `embedding_at` y no un `EXISTS` sobre fragmentos para que `pendientes_de_embedding` siga siendo un filtro sobre una sola tabla. La migración pone `embedding_at = NULL` en las notas indexadas solo como parte del reindexado (decisión 6), no en el `upgrade`.

### 5. Búsqueda: mejor fragmento por nota, con sobre-muestreo

`buscar_por_similitud(query_vec, top_k, filtros)` conserva firma y tipo de retorno. Internamente:

1. Ordena `noticia_fragmentos` por distancia coseno, unida a `noticias` para aplicar los mismos filtros de hoy, y trae `top_k × 4` fragmentos (mínimo 40).
2. Agrupa por nota quedándose con la menor distancia y devuelve las primeras `top_k` notas.
3. Si tras agrupar hay menos de `top_k` notas y la consulta devolvió el límite completo, repite duplicando el límite hasta completar `top_k` o agotar los fragmentos.

La consulta corre con `SET LOCAL hnsw.iterative_scan = relaxed_order` (pgvector ≥ 0.8) para que los filtros selectivos no devuelvan menos filas que las pedidas. Con unos 6.500 vectores el costo es despreciable.

- Puntaje por máximo (mejor fragmento) y no promedio: es lo que se evaluó, y una nota es relevante si alguna parte responde la consulta.
- Alternativa descartada, `DISTINCT ON (noticia_id)` en SQL: obliga a ordenar por `noticia_id` antes que por distancia y el planificador deja de usar el índice HNSW.

### 6. Reindexado desde la Mac por túnel SSH

El reindexado de las 2.490 notas se corre en la Mac con el mismo comando, contra la base del servidor a través de un túnel (`ssh -L 5433:127.0.0.1:5432 mordor`). En la M4, e5 indexó el corpus congelado completo en 16 a 36 segundos; el corpus entero lleva del orden de 5 minutos. El servidor solo recibe inserciones.

- Alternativa, correr en el servidor con `--threads 2` y pausas entre lotes: queda disponible (el flag existe para la ingesta diaria), pero no es el camino elegido por el antecedente del reinicio.
- Alternativa descartada, exportar vectores a un archivo y cargarlos: agrega un formato y un comando de carga que no se vuelven a usar.

La ingesta diaria sigue corriendo en el servidor: indexa unas pocas notas por día, con `torch.set_num_threads` limitado por `--threads` (por defecto 2 en el scheduler).

### 7. La evaluación usa el código de producción

`scripts/evaluar_retrieval.py` suma el sistema «e5 fragmentado + título» importando `fragmentar` y `texto_para_indexar` del paquete, en lugar de una copia. Se reportan dos variantes, con y sin limpieza, porque la evaluación del 2026-11-14 se hizo sin limpieza.

Criterio para desplegar: sobre el corpus congelado, MRR y nDCG@5 del sistema nuevo no inferiores a los de «e5 truncado + título» (0,629 y 0,519) más allá del ruido del bootstrap, y estrictamente superiores a producción (0,558 y 0,474).

## Risks / Trade-offs

- [La limpieza borra texto legítimo, por ejemplo una oración que el medio repite a propósito] → Se conserva siempre la primera aparición; test con notas reales de cada fuente; la evaluación compara con y sin limpieza.
- [Notas largas con muchos fragmentos ganan por tener más oportunidades de coincidir] → Es inherente al puntaje por máximo; la evaluación ya lo incluye. La limpieza reduce los casos extremos (la nota de 68.680 tokens es casi toda repetición).
- [Filtros muy selectivos devuelven menos de `top_k` notas] → Búsqueda iterativa de pgvector más el reintento con límite duplicado.
- [`distancia` cambia de escala respecto del índice anterior] → Ningún consumidor aplica un umbral sobre `distancia` (MCP y CLI solo la muestran); se verifica en tareas.
- [Durante el reindexado hay notas sin fragmentos y la búsqueda devuelve menos resultados] → Se reindexa en una ventana de pocos minutos; la búsqueda no cae en ningún momento.
- [La evaluación tiene 23 consultas y el juicio de relevancia se armó por pooling con los sistemas anteriores] → Se documenta como limitación; no se afirma mejora significativa frente a «truncado + título».
- [El título largo deja al fragmento por encima de 512 tokens] → Título limitado a 48 tokens y test que verifica que ningún fragmento del corpus supera el máximo del modelo.

## Migration Plan

1. Desplegar el código y aplicar la migración `0009` (crea tabla e índice; no toca datos). La búsqueda sigue leyendo `noticias.embedding` mientras `FRAGMENTOS_ACTIVOS=false`.
2. Backup de la base (`scripts/backup_db.sh`).
3. Reindexar desde la Mac por túnel: `embed --reindexar`. Llena `noticia_fragmentos` sin borrar `noticias.embedding`.
4. Verificar conteos (toda nota con `embedding_at` tiene al menos un fragmento) y repetir la evaluación.
5. Activar `FRAGMENTOS_ACTIVOS=true` y reiniciar el MCP y el scheduler. Prueba de humo con `search`.

**Vuelta atrás**: `FRAGMENTOS_ACTIVOS=false` y reiniciar. Los vectores viejos siguen en `noticias.embedding`. Las notas ingresadas después de activar quedan sin vector viejo; si la vuelta atrás fuera definitiva hay que correr `embed` en modo anterior para ellas.

El flag y la columna vieja se eliminan en un cambio posterior.

## Open Questions

- ¿El scheduler de ingesta puede correr `embed` con 2 hilos sin riesgo, o conviene revisar antes la refrigeración del servidor? La carga diaria es de pocas notas, pero es la misma máquina.
- ¿Conviene exponer más adelante el fragmento coincidente al chatbot para que cite el pasaje? Fuera de este cambio.
