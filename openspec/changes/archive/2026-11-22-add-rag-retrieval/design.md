## Context

El corpus tiene 1558 noticias con embeddings `vector(768)` (modelo `intfloat/multilingual-e5-base`, poblados en F4). La capa de storage expone `buscar_por_similitud(vec, top_k, filtros)` con HNSW coseno. Lo que falta es el módulo que tome un query en lenguaje natural, lo embeba con el mismo modelo, filtre por metadatos opcionales y retorne los top-k artículos con distancia y rank — sin generar respuesta en prosa (eso es tarea del agente cliente de F6).

F4 también dejó pendiente la decisión sobre cuál de los 5 embedders es el definitivo para producción. La respuesta requiere métricas de IR sobre un eval set anotado. F5 provee exactamente esas métricas; se aprovecha el mismo eval set para cerrar F4 sin duplicar trabajo ni sesiones con la co-directora.

## Goals / Non-Goals

**Goals:**
- Módulo `femiscraper/rag/` con contrato público estable que F6 pueda importar directamente
- Subcomando CLI `search` para demos, tests manuales y consumo desde scripts
- Métricas IR implementadas y testeadas con rankings sintéticos calculables a mano
- Baseline BM25 para comparación lexical vs semántica
- Eval set con 20 queries anotadas (7 tipos) + notebook que corre la matriz completa
- Extensión backwards-compatible de `buscar_por_similitud` para listas de filtros

**Non-Goals:**
- Generación de respuesta en lenguaje natural (responsabilidad del agente cliente en F6)
- Re-ranking con cross-encoder
- Chunking sub-artículo
- Auto-detección de filtros desde el query en lenguaje natural
- Memoria conversacional o multi-turn
- Evaluación de faithfulness / hallucination (requiere generación)

## Decisions

### 1. Retrieval-only, sin LLM en F5

El plan original de F5 incluía un LLM local para generación. Se descartó porque: (a) la filosofía MCP es que las tools retornan datos, no prosa — el agente cliente sintetiza; (b) elimina la dependencia de Ollama en el proyecto; (c) permite defender F5 con métricas de IR estándar sin necesidad de evaluación humana de la calidad generativa.

Alternativa descartada: LLM local con Ollama. Riesgo: latencia alta, requisitos de hardware, eval subjetivo difícil de defender en el TF.

### 2. `RAGFilters` como dataclass frozen

Filtros como un dataclass inmutable (`frozen=True`) en lugar de `dict` libres: validación de invariantes en construcción (`fecha_desde <= fecha_hasta`, clasificaciones válidas), tipado estático completo, hashable. El método `to_repo_dict()` serializa al formato que espera `buscar_por_similitud` omitiendo `None`.

Alternativa descartada: pasar dict directamente al CLI/Retriever. Pierde validación temprana y hace el código más frágil.

### 3. `Retriever` singleton por sesión

El `Retriever` carga el embedder en el constructor (una vez) y reutiliza la misma instancia para todas las queries. El CLI construye el retriever antes de leer la query (`_build_retriever` separado para poder mockearlo en tests). F6 hará lo mismo: instancia global al iniciar el server.

Alternativa descartada: cargar el embedder por query. El modelo local toma ~10s de carga — inaceptable para latencia por query.

### 4. Output JSON como default del CLI

El subcomando `search` produce JSON estructurado por defecto (`--output json`), con flag `--output text` para uso interactivo. F6/MCP consumirá JSON. El texto es sólo para conveniencia humana.

### 5. Evaluación in-memory en el notebook, no via DB

El notebook cachea los vectores del corpus en `.npy` y calcula distancias coseno con NumPy — en lugar de hacer 5 × 20 = 100 queries a la DB con distintos embedders. Ventajas: rápido en corridas sucesivas (< 1 min tras primera), independiente de la DB durante el análisis, permite comparar embedders sin re-embeber el corpus en Postgres.

Nota: el notebook usa `cosine_topk` propio; el sistema de producción usa `buscar_por_similitud` con HNSW — los resultados son equivalentes pero no idénticos por diferencias en el índice HNSW.

### 6. Métricas con `nan` para relevantes vacíos

`mrr`, `precision_at_k`, `recall_at_k`, `ndcg_at_k` retornan `float('nan')` si `relevantes` está vacío — en lugar de 0.0 o levantar error. Esto permite distinguir "la query fue evaluada y ningún doc fue relevante" (retorna 0.0) de "la query no tiene anotaciones" (retorna nan y se excluye del promedio en el notebook).

### 7. Extensión backwards-compatible de `buscar_por_similitud`

Se agrega soporte para `list`/`tuple`/`set`/`frozenset` en los filtros `clasificacion` y `fuente` usando `Noticia.clasificacion.in_(list(val))`. Los callers existentes que pasan scalar siguen funcionando — la rama `isinstance` preserva el comportamiento anterior.

## Risks / Trade-offs

- **Sesión con co-directora como bloqueante**: los milestones 17-20 (eval completo + docs) no pueden correr sin los `relevant_ids` anotados. Mitigación: el borrador de 20 queries se entrega con candidatos BM25 pre-calculados para acelerar la sesión.
- **20 queries es poco para significancia estadística**: el eval es ilustrativo, no inferencial. Se documenta explícitamente en `docs/eval_retrieval.md` con la limitación.
- **Modelo ganador puede tener dim ≠ 768**: el milestone 22 (condicional) cubre el re-embeber del corpus y la migración Alembic. Si no cambia la dim, es un cambio de settings únicamente.
- **BM25 puede ganar al semántico**: resultado legítimo para el informe académico — el análisis cualitativo mostrará en qué tipos de query cada uno es superior.

## Open Questions

- ¿La co-directora tiene disponibilidad la semana del 31-may para la sesión de anotación? (bloqueante para milestones 17-20)
- ¿Se incluye `numpy` como dependencia explícita o ya viene transitiva por `sentence-transformers`? (verificar al crear el notebook)
