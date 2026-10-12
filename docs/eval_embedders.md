# Evaluación de modelos de embeddings — cierre de F4

Fecha: 2026-10-12. Metodología completa, métricas y referencias: `docs/eval_retrieval.md`.
Reproducir: `python scripts/evaluar_retrieval.py --json salida.json` (imagen serve).

## Decisión

**Se mantiene `intfloat/multilingual-e5-base`** (768 dimensiones) como modelo de embeddings de
producción. Es el mejor de los tres evaluados, con diferencias significativas contra los otros dos.
No hace falta re-embeber el corpus ni cambiar `EMBEDDING_MODEL` / `EMBEDDING_DIM`.

---

## 1. Modelos evaluados

| Modelo | Base | Parámetros | Lee hasta | Entrenamiento | Notas |
|---|---|---:|---:|---|---|
| `intfloat/multilingual-e5-base` | XLM-RoBERTa | 278 M | **512 tokens** | Contrastivo débilmente supervisado sobre pares texto–texto multilingües, luego ajuste supervisado (Wang et al., 2022, 2024) | Usa prefijos `query:` y `passage:`: distingue la consulta corta del documento largo |
| `sentence-transformers/paraphrase-multilingual-mpnet-base-v2` | XLM-RoBERTa (destilado de MPNet) | 278 M | **128 tokens** | Destilación multilingüe de un modelo de paráfrasis en inglés (Reimers y Gurevych, 2019, 2020) | Pensado para similitud entre oraciones, no para documentos largos |
| `hiiamsid/sentence_similarity_spanish_es` | BETO (BERT en español) | 110 M | **512 tokens** | BETO (Cañete et al., 2020) ajustado para similitud semántica en español | Único monolingüe en español |

Los tres producen vectores de 768 dimensiones (la columna `embedding vector(768)` no cambiaría).

> [!important] Cuánto texto lee cada modelo
> Las noticias del corpus tienen en promedio **549 palabras**. Un modelo trunca lo que excede su
> límite. **mpnet lee unas 90 palabras** (128 tokens): ve el título y el primer párrafo. e5 y BETO
> leen unas 350 (512 tokens). Explica buena parte de la debilidad de mpnet en noticias completas.

### Excluidos del plan original

El plan de F4 incluía dos modelos comerciales: `voyage-3` (Voyage AI, 1024 dim) y
`text-embedding-3-small` (OpenAI, 1536 dim). **Se excluyeron** (2026-10-12):

- El proveedor de modelos del proyecto (OpenCode Go) **no ofrece embeddings**: ninguno de sus 38
  modelos es de embeddings y el endpoint `/v1/embeddings` no existe (verificado: HTTP 404).
- Sumar dos APIs pagas era una dependencia nueva solo para comparar.
- Exigía enviar el corpus a terceros, cuando los modelos abiertos corren en el propio servidor.
- Ambos tienen otra dimensión: adoptarlos exigía una migración de la columna `embedding`.

---

## 2. Resultados

Corpus congelado de 206 noticias, 23 consultas evaluadas, juicios validados por la co-directora y
completados por pooling. Detalle en `docs/eval_retrieval.md`.

| Modelo | MRR | P@5 | R@5 | nDCG@5 | Tiempo de embebido* |
|---|---:|---:|---:|---:|---:|
| **multilingual-e5-base** | **0,558** | **0,296** | **0,422** | **0,474** | 68 s |
| paraphrase-multilingual-mpnet | 0,411 | 0,209 | 0,201 | 0,275 | 23 s |
| spanish-similarity (BETO) | 0,362 | 0,148 | 0,251 | 0,268 | 67 s |
| *Referencia: BM25 (sin modelo)* | *0,551* | *0,278* | *0,366* | *0,417* | — |

\* Corpus de 206 noticias más 26 consultas, en CPU (Mordor, 8 núcleos, sin GPU), incluida la carga
del modelo. Para el corpus completo de producción (717 relevantes) e5 tarda del orden de 4 minutos.

### Significancia (bootstrap pareado sobre las 23 consultas)

| Comparación | Métrica | Diferencia | IC 95 % | p |
|---|---|---:|---|---:|
| e5 vs BETO | MRR | **+0,196** | [+0,016; +0,373] | **0,032** |
| e5 vs BETO | nDCG@5 | **+0,206** | [+0,059; +0,362] | **0,006** |
| e5 vs mpnet | nDCG@5 | **+0,200** | [+0,016; +0,389] | **0,031** |
| e5 vs mpnet | MRR | +0,147 | [−0,056; +0,348] | 0,149 |
| e5 vs BM25 | MRR | +0,007 | [−0,162; +0,179] | 0,950 |

**e5 es significativamente mejor que BETO** en las dos métricas y **mejor que mpnet ordenando
resultados** (nDCG@5). Contra BM25 no hay diferencia (ver `docs/eval_retrieval.md` §7).

---

## 3. Por qué gana e5

1. **Lee más texto** que mpnet (512 contra 128 tokens).
2. **Está entrenado para recuperación**, no solo para similitud entre oraciones: los prefijos
   `query:` / `passage:` le enseñan que una consulta de 5 palabras y una noticia de 500 juegan roles
   distintos. mpnet y BETO tratan la consulta y el documento como dos oraciones a comparar.
3. **El español monolingüe no compensó**: BETO conoce mejor el idioma, pero su ajuste es para
   similitud de oraciones cortas (STS), no para recuperar documentos.

Coincide con lo reportado en MTEB (Muennighoff et al., 2023): los modelos E5 entrenados para
recuperación superan a los de paráfrasis en tareas de retrieval.

---

## 4. Estado de F4

| Ítem | Estado |
|---|---|
| Infraestructura (pgvector + HNSW + pipeline de embeddings) | ✅ En producción desde mayo de 2026 |
| Eval set anotado y validado | ✅ 26 consultas, validadas en la sesión B1 (2026-10-12) |
| Evaluación comparativa de embedders | ✅ Este documento (3 abiertos; comerciales excluidos con justificación) |
| Modelo seleccionado | ✅ `multilingual-e5-base` (sin cambios) |

---

## Referencias

- Cañete, J., Chaperon, G., Fuentes, R., Ho, J.-H., Kang, H. y Pérez, J. (2020). Spanish pre-trained BERT model and evaluation data. *PML4DC Workshop, ICLR 2020*.
- Muennighoff, N., Tazi, N., Magne, L. y Reimers, N. (2023). MTEB: Massive Text Embedding Benchmark. *Proceedings of EACL 2023*.
- Reimers, N. y Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. *Proceedings of EMNLP-IJCNLP 2019*.
- Reimers, N. y Gurevych, I. (2020). Making monolingual sentence embeddings multilingual using knowledge distillation. *Proceedings of EMNLP 2020*.
- Wang, L., Yang, N., Huang, X., Jiao, B., Yang, L., Jiang, D., Majumder, R. y Wei, F. (2022). Text embeddings by weakly-supervised contrastive pre-training. *arXiv:2212.03533*.
- Wang, L., Yang, N., Huang, X., Yang, L., Majumder, R. y Wei, F. (2024). Multilingual E5 text embeddings: A technical report. *arXiv:2402.05672*.
- Ver además las referencias de evaluación en `docs/eval_retrieval.md`.
