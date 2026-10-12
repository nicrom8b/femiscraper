# ADR 0003: Búsqueda híbrida (embeddings + BM25) en el retrieval

## Estado

Diferida — 2026-10-12. El retrieval de producción sigue siendo solo semántico (e5 + pgvector).
Se re-evalúa después del scraping histórico.

## Contexto

La evaluación de F5 (`docs/eval_retrieval.md`) comparó, sobre el corpus congelado de 206 noticias y
23 consultas validadas por la co-directora:

| Sistema | MRR | P@5 | R@5 | nDCG@5 |
|---|---:|---:|---:|---:|
| multilingual-e5-base (producción) | 0,558 | 0,296 | 0,422 | 0,474 |
| BM25 | 0,551 | 0,278 | 0,366 | 0,417 |
| Híbrido e5 + BM25 (RRF, k = 60) | 0,603 | 0,304 | 0,410 | 0,465 |

**Hallazgo:** e5 y BM25 empatan en el total (MRR +0,007, p = 0,95), pero se complementan por tipo
de consulta: e5 es mejor en lo temático y lo geográfico (MRR 0,917 y 0,875), BM25 en lo temporal y
la modalidad (0,567 y 0,444), donde importan fechas y palabras exactas ("arma blanca", "asfixia").
Fusionar los dos rankings con Reciprocal Rank Fusion (Cormack, Clarke y Büttcher, 2009) sube el MRR
a 0,603, **pero sin significancia** (+0,045 sobre e5, p = 0,54) y con un leve costo en nDCG@5
(−0,009): gana donde cada sistema es débil y pierde algo donde e5 era muy fuerte.

> Una primera estimación, fusionando solo las 10 primeras posiciones de cada sistema, había dado
> ganancia en las cuatro métricas. Con listas de 50, como corresponde a RRF, esa ventaja desaparece
> en parte. El número válido es el de esta tabla.

### Costo de implementarlo

BM25 no es un modelo: es un cálculo estadístico sobre las palabras. **Seguiría habiendo un solo
modelo (e5).**

| Opción | Cómo | Base de datos | ¿Reproduce lo medido? |
|---|---|---|---|
| A. Texto completo de Postgres | Columna `tsvector` en español + índice GIN | +~1,9 MB (≈ 3,5 % de la tabla `noticias`, 53 MB) y una migración | No exactamente: `ts_rank` puntúa distinto que BM25 y usa raíces |
| **B. BM25 en memoria del MCP** | `rank_bm25` (ya es dependencia), índice armado al arrancar y refrescado tras cada ingesta | **Nada** | **Sí**, es el cálculo evaluado |

## Decisión

**Diferir.** No se implementa ahora:

1. **La mejora no está demostrada:** con 23 consultas la diferencia no es significativa, y en nDCG@5
   el híbrido queda igual o apenas debajo de e5.
2. **El corpus va a cambiar:** el scraping histórico (desde 2020) puede cuadruplicar la colección.
   El comportamiento relativo de la búsqueda léxica y la semántica depende del tamaño y la mezcla
   del corpus; medir ahora y decidir después sería decidir sobre otra colección.
3. **Prioridad del TF:** el cierre académico y el scraping histórico van primero.

## Relación con el ADR 0002

No compiten: el ADR 0002 (Jev, Laya) trata **qué noticias entran** al índice (capa 1); este, **en
qué orden se devuelven** las que ya están (retrieval). La única superposición posible sería usar un
modelo de decisión como *reranker* sobre los resultados, una alternativa a este ADR para la misma
etapa. No está evaluada.

## Criterios para retomar

- Terminó el scraping histórico y el corpus de evaluación se amplió (nuevo corte y, si hace falta,
  nuevas consultas).
- Se repite `scripts/evaluar_retrieval.py` y el híbrido supera a e5 **con significancia** en MRR o
  nDCG@5, **sin empeorar** las consultas geográficas y de contexto.
- Vía de implementación preferida: opción B (reproduce lo medido, no toca el esquema). Si el corpus
  supera las decenas de miles de noticias, evaluar la opción A y volver a medir.

## Referencias

- `docs/eval_retrieval.md` (metodología, métricas, significancia) y `docs/eval_retrieval_resultados_2026-10-12.json`.
- Cormack, G. V., Clarke, C. L. A. y Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. *SIGIR 2009*.
- Robertson, S. y Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in IR*, 3(4).
- ADR 0002 (modelos de decisión para la capa 1).
