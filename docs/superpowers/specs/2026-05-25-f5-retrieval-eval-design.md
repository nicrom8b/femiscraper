# F5 — Sistema de Retrieval y evaluación (diseño)

**Fecha**: 2026-05-25
**Autor**: Jorge Justino Riera
**Estado**: Design — esperando aprobación para pasar a writing-plans
**Reemplaza**: el plan original de F5 en `01 - Projects/Fases TF/F5 - Implementacion RAG.md` (que asumía LLM local + generación dentro del sistema)

---

## 1. Resumen

F5 implementa la **R de "RAG"**: dado un query en lenguaje natural, devuelve los `top_k` artículos más relevantes del corpus como datos estructurados. La "G" (generación de respuesta en prosa) se delega al agente cliente que consuma F6 (MCP) — típicamente Claude Desktop, Cursor o cualquier LLM-agent capaz de citar fuentes.

Esta decisión simplifica F5 sustancialmente respecto del plan original, y reasigna el "entregable académico de calidad generativa" hacia un **eval de calidad de retrieval**, defendible con métricas estándar de IR (MRR, P@k, Recall@k, nDCG@k) sobre un eval set anotado con la co-directora.

Además, F5 absorbe los chunks pendientes de F4 (eval comparativo de 5 embedders, baseline BM25, decisión escrita) reusando el mismo eval set — una sola sesión de anotación cierra ambas fases.

---

## 2. Decisiones de diseño

| Decisión | Opción elegida | Razón |
|---|---|---|
| Alcance de F5 | **Retrieval-only** | Alineado con la filosofía MCP (tools devuelven datos, no prosa). La síntesis ocurre en el agente cliente. |
| LLM dentro de F5 | **Ninguno** | El embedder (e5-base de F4) sigue siendo el único modelo del módulo. No hay LLM generativo en F5. |
| Sofisticación del retrieval | **Top-k artículo completo, sin re-rank** | Validado en F4 (smoke test 2026-05-22). Chunking y re-rank quedan como follow-up si la eval lo justifica. |
| Filtros | **Explícitos via flags CLI / parámetros API** | Predecible, testeable. Auto-detección queda como follow-up. |
| Interfaz | **Módulo Python + subcomando CLI `search`** | F6 importa `Retriever` directamente; CLI sirve para tests manuales y demos. |
| Output format del CLI | **JSON estructurado** + flag `--output text` para humanos | JSON es lo que verá F6/MCP; texto es para uso interactivo. |
| Eval | **20 queries con relevant_ids anotados** | Métricas MRR/P@k/Recall@k/nDCG@k + análisis cualitativo. |
| Baseline | **BM25 sobre el mismo corpus** | Comparación lexical vs semántica — chunk D pospuesto de F4. |
| Embedders evaluados | **5** (3 open + Voyage + OpenAI) | Cierra los chunks D–G de F4 con un solo set de anotación. |

---

## 3. Arquitectura del módulo

```
femiscraper/rag/
├── __init__.py
├── retriever.py         # Retriever — embedding del query + buscar_por_similitud + scoring
├── filters.py           # RAGFilters dataclass + helpers para flags CLI
└── eval/
    ├── __init__.py
    ├── eval_set.py      # carga data/rag_eval_set.yaml
    ├── metrics.py       # MRR, P@k, Recall@k, nDCG@k
    └── bm25.py          # baseline BM25 sobre el corpus

data/
└── rag_eval_set.yaml    # 20 queries con relevant_ids (anotadas con co-directora)

docs/
├── eval_embedders.md    # tabla 5 embedders — cierra F4 (chunks D–G)
└── eval_retrieval.md    # MRR/P@k/Recall del embedder elegido + comparación con BM25

notebooks/
├── evaluacion_retrieval.ipynb     # corre todo el eval, genera ambas tablas
└── cache/eval_embeddings/         # .npy cache (gitignored)
```

### Justificación del corte

- Un único contrato público (`Retriever.retrieve`) que F6 y el CLI consumen.
- `filters.py` separado para que el helper de "RAGFilters desde args CLI" sea testeable sin tocar el `Retriever`.
- `eval/` espejo del patrón propuesto originalmente para F4 — notebook como artefacto académico citable, módulo de métricas como código reutilizable.
- Sin LLM, sin prompts, sin context builder, sin Ollama, sin ClaudeClient.

---

## 4. Componentes y contratos

### `filters.py`

```python
from dataclasses import dataclass, asdict
from datetime import date
from typing import Sequence

CLASIFICACIONES_VALIDAS = frozenset({"femicidio", "tentativa", "irrelevante", "sin_clasificar"})

@dataclass(frozen=True)
class RAGFilters:
    clasificacion: Sequence[str] | None = None
    fuente: Sequence[str] | None = None
    fecha_desde: date | None = None
    fecha_hasta: date | None = None

    def __post_init__(self) -> None:
        if self.fecha_desde and self.fecha_hasta and self.fecha_desde > self.fecha_hasta:
            raise ValueError(f"fecha_desde {self.fecha_desde} > fecha_hasta {self.fecha_hasta}")
        if self.clasificacion:
            invalidas = set(self.clasificacion) - CLASIFICACIONES_VALIDAS
            if invalidas:
                raise ValueError(f"clasificaciones invalidas: {invalidas}; validas: {CLASIFICACIONES_VALIDAS}")

    def to_repo_dict(self) -> dict:
        """Convierte a dict para buscar_por_similitud, omitiendo None."""
        return {k: v for k, v in asdict(self).items() if v is not None}
```

### `retriever.py`

```python
from dataclasses import dataclass
from time import monotonic_ns
from femiscraper.embeddings.embedder import Embedder
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository
from femiscraper.rag.filters import RAGFilters

MAX_TOP_K = 100

@dataclass
class RetrievedDoc:
    noticia: Noticia
    distancia: float
    rank: int           # 1-based

@dataclass
class RetrievalResult:
    docs: list[RetrievedDoc]
    query: str
    embedder_model: str
    filtros: RAGFilters
    duracion_ms: int

class Retriever:
    def __init__(self, embedder: Embedder, repo: NoticiaRepository, top_k: int = 5) -> None:
        if top_k <= 0 or top_k > MAX_TOP_K:
            raise ValueError(f"top_k debe estar en [1, {MAX_TOP_K}]; recibido {top_k}")
        self._embedder = embedder
        self._repo = repo
        self._top_k = top_k

    def retrieve(self, query: str, filtros: RAGFilters | None = None) -> RetrievalResult:
        if not query or not query.strip():
            raise ValueError("query no puede estar vacio")
        filtros = filtros or RAGFilters()
        t0 = monotonic_ns()
        vec = self._embedder.embed_query(query)
        resultados = self._repo.buscar_por_similitud(
            vec, top_k=self._top_k, filtros=filtros.to_repo_dict() or None
        )
        docs = [RetrievedDoc(noticia=n, distancia=d, rank=i + 1) for i, (n, d) in enumerate(resultados)]
        duracion_ms = (monotonic_ns() - t0) // 1_000_000
        return RetrievalResult(
            docs=docs,
            query=query,
            embedder_model=self._embedder.name,
            filtros=filtros,
            duracion_ms=duracion_ms,
        )
```

### CLI — subcomando `search`

```bash
uv run python -m femiscraper.main search "femicidio en La Quiaca 2025" \
    --top-k 5 \
    --fuente todojujuy --fuente pregon \
    --fecha-desde 2025-01-01 --fecha-hasta 2025-12-31 \
    --output json
```

Output `--output json` (default):

```json
{
  "query": "femicidio en La Quiaca 2025",
  "embedder_model": "intfloat/multilingual-e5-base",
  "duracion_ms": 87,
  "filtros": {"fuente": ["todojujuy", "pregon"], "fecha_desde": "2025-01-01", "fecha_hasta": "2025-12-31"},
  "docs": [
    {"rank": 1, "id": 287, "titulo": "...", "fuente": "todojujuy", "fecha": "2025-05-12", "url": "...", "distancia": 0.1204, "contenido": "..."},
    ...
  ]
}
```

Output `--output text`:

```
Query: "femicidio en La Quiaca 2025"  (5 resultados en 87 ms, modelo: e5-base)
  [1] (0.1204) todojujuy 2025-05-12 | Encontraron muerta a una mujer en La Quiaca...
  [2] (0.1487) pregon    2025-04-15 | Investigan un posible femicidio en La Quiaca...
  ...
```

---

## 5. Data flow

```
┌─────────────────────────────────────────────────┐
│ CLI / F6 (MCP server)                           │
│  Retriever.retrieve("femicidio en La Quiaca",   │
│                     filtros=RAGFilters(...))    │
└──────────────────┬──────────────────────────────┘
                   ▼
┌─────────────────────────────────────────────────┐
│ 1. validar query no vacio                       │
│ 2. embedder.embed_query(query)                  │
│    -> vec: list[float] (dim=768)                │
└──────────────────┬──────────────────────────────┘
                   ▼
┌─────────────────────────────────────────────────┐
│ 3. repo.buscar_por_similitud(                   │
│      vec, top_k=5,                              │
│      filtros=filtros.to_repo_dict() or None)    │
│    SQL: vector_cosine_ops + HNSW index          │
└──────────────────┬──────────────────────────────┘
                   ▼
┌─────────────────────────────────────────────────┐
│ 4. mapear a [RetrievedDoc(noticia, dist, rank)] │
│    medir duracion_ms                            │
└──────────────────┬──────────────────────────────┘
                   ▼
              RetrievalResult
```

### Invariantes

- El embedder se carga una sola vez por instancia de `Retriever` (en el constructor). Las queries siguientes reusan la misma instancia.
- `RAGFilters → dict` interno antes de pasar al repo. Si todos los campos son `None`, se pasa `filtros=None` (no `{}`) para no tocar el path de SQL con WHERE adicionales.
- `duracion_ms` mide desde antes del `embed_query` hasta después de mapear los resultados.

---

## 6. Manejo de errores

| Caso | Comportamiento |
|---|---|
| `query` vacío o sólo whitespace | `ValueError("query no puede estar vacio")` antes de embeber |
| `top_k <= 0` o `top_k > 100` | `ValueError` con rango válido — en el constructor del `Retriever` |
| Embedder falla al embeber query | Propaga la excepción al caller; F6 lo convierte en error MCP |
| `buscar_por_similitud` devuelve 0 resultados | `RetrievalResult.docs = []`, sin excepción |
| `fecha_desde > fecha_hasta` | `ValueError` en `RAGFilters.__post_init__` (antes de gastar cómputo) |
| `clasificacion` con valores inválidos | `ValueError` en `RAGFilters.__post_init__` con la lista válida |
| Embedder con dim distinta a `vector(768)` | `repo.buscar_por_similitud` ya lo detecta y rompe; F5 no necesita validar |

### Logging

- `INFO` por query: `query`, `filtros.to_repo_dict()`, `top_k`, `duracion_ms`, `len(docs)`.
- `DEBUG`: además de lo anterior, los `id`s y distancias del top-k.
- Nunca loguear el embedding completo ni el `contenido` de los docs.

---

## 7. Metodología de evaluación

Un único notebook (`notebooks/evaluacion_retrieval.ipynb`) corre toda la matriz. Outputs: dos `.md` para el informe.

### 7.1 Eval set — `data/rag_eval_set.yaml`

20 queries anotadas con la co-directora. Estructura:

```yaml
- id: q01
  tipo: geografica
  query: "femicidios en La Quiaca durante 2025"
  relevant_ids: [142, 287, 891]
  notas: "Caso S.M. (q1 2025) y caso R.G. (q3 2025) — confirmados con co-directora 2026-MM-DD"

- id: q02
  tipo: vinculo
  query: "femicidios cometidos por la pareja en Jujuy"
  relevant_ids: [...]
  notas: "..."
```

### 7.2 Cobertura temática (7 tipos)

| Tipo | Ejemplo de query | Por qué |
|---|---|---|
| Geográfica | "femicidios en Palpalá" | Lugar mencionado en el contenido |
| Temporal | "femicidios en 2025" | Filtro temporal implícito |
| Vínculo | "femicidios cometidos por la pareja" | Atributo en el contenido, no en metadatos |
| Modalidad | "femicidios con arma blanca" | Detalle textual específico |
| Interseccional | "femicidios de mujeres indígenas" | Cruce de dos atributos |
| Estado judicial | "femicidios con condena firme" | Trayectoria del caso |
| Open-ended | "violencia institucional en Jujuy" | Query amplia sin foco |

### 7.3 Matriz de evaluación

**5 embedders × 20 queries + 1 baseline BM25**:

| Embedder | Origen | Dim | Costo eval |
|---|---|---|---|
| `paraphrase-multilingual-mpnet-base-v2` | open | 768 | $0 |
| `hiiamsid/sentence_similarity_spanish_es` | open | 768 | $0 |
| `intfloat/multilingual-e5-base` ★ producción | open | 768 | $0 |
| `voyage-3` | Voyage AI | 1024 | ~$0.02 |
| `text-embedding-3-small` | OpenAI | 1536 | ~$0.01 |
| BM25 (baseline lexical) | — | — | $0 |

### 7.4 Métricas

Para cada combinación (sistema × query):

| Métrica | Definición | Implementación |
|---|---|---|
| MRR | `1 / rank` del primer `relevant_id` en el top-k, o 0 si no aparece | `eval/metrics.py:mrr()` |
| P@5, P@10 | `|relevantes ∩ top_k| / k` | `precision_at_k()` |
| Recall@5, @10 | `|relevantes ∩ top_k| / |relevantes|`; si `|relevantes| == 0`, retorna `nan` y la query se reporta como N/A en la tabla agregada (no entra al promedio) | `recall_at_k()` |
| nDCG@5 | DCG@5 / IDCG@5 con `rel ∈ {0, 1}` | `ndcg_at_k()` |
| Tiempo por query (ms) | embed_query + buscar_por_similitud | medido en el notebook |

Los tests de `metrics.py` usan rankings sintéticos con expectativas calculables a mano (ej. `MRR=1/3` cuando el primer relevante está en pos 3).

### 7.5 Artefactos de salida

#### `docs/eval_embedders.md` (cierra F4)

```markdown
# Evaluación comparativa de embedders

| Modelo | Dim | MRR | P@5 | Recall@5 | nDCG@5 | Tiempo/q | Costo total | Notas |
|---|---|---|---|---|---|---|---|---|
| mpnet-multilingual | 768 | ... | ... | ... | ... | ... | $0 | ... |
| hiiamsid es | 768 | ... | ... | ... | ... | ... | $0 | ... |
| e5-base multilingual ★ | 768 | ... | ... | ... | ... | ... | $0 | producción provisoria |
| voyage-3 | 1024 | ... | ... | ... | ... | ... | $0.02 | ... |
| text-embedding-3-small | 1536 | ... | ... | ... | ... | ... | $0.01 | ... |

## Modelo seleccionado
... (e5-base o el ganador) ...

## Justificación
... (calidad / costo / latencia / reproducibilidad) ...

## Plan de acción
- Si gana otro modelo ≠ e5-base: re-embeber el corpus con el ganador y actualizar `EMBEDDING_MODEL` + `EMBEDDING_DIM` en settings.
- Si gana e5-base: confirmar la elección provisoria.
```

#### `docs/eval_retrieval.md` (entregable F5)

```markdown
# Evaluación del retrieval semántico

## Sistema vs baseline

| Sistema | MRR | P@5 | Recall@5 | nDCG@5 |
|---|---|---|---|---|
| {modelo ganador} (semántico) | ... | ... | ... | ... |
| BM25 (lexical) | ... | ... | ... | ... |

## Análisis cualitativo por tipo de query
... 7 sub-secciones, una por tipo, con ejemplos donde gana semántico y donde gana BM25 ...

## Conclusiones
... ¿el semántico vale la pena vs. BM25? ¿en qué tipos de query? ¿hay queries donde ninguno funciona? ...
```

### 7.6 Cache de embeddings

Para cada embedder, los vectores del corpus se cachean en `notebooks/cache/eval_embeddings/<name_safe>.npy`. La primera ejecución del notebook descarga modelos y embebe todo el corpus (~5-10 min para los locales, llamadas API para los comerciales). Las ejecuciones posteriores leen del cache y corren las métricas en < 1 min. La carpeta `cache/` está gitignored.

---

## 8. Estrategia de testing

### Tests rápidos (sin DB, sin embedder real)

**`tests/rag/test_retriever.py`** — con `FakeEmbedder` (ya existe en `tests/embeddings/conftest.py`) y `repo` mockeado:

- `test_retrieve_devuelve_top_k_ordenado_por_distancia`
- `test_retrieve_propaga_filtros_al_repo`
- `test_retrieve_query_vacio_levanta_error`
- `test_retrieve_query_solo_whitespace_levanta_error`
- `test_retrieve_top_k_invalido_en_constructor_levanta_error`
- `test_retrieve_rank_es_1_based`
- `test_retrieve_devuelve_lista_vacia_si_no_hay_matches` (sin excepción)
- `test_retrieve_duracion_ms_es_positiva`
- `test_retrieve_pasa_filtros_none_al_repo_cuando_ragfilters_vacio`

**`tests/rag/test_filters.py`**:

- `test_ragfilters_fecha_desde_mayor_que_hasta_levanta_error`
- `test_ragfilters_clasificacion_invalida_levanta_error`
- `test_ragfilters_to_repo_dict_omite_keys_none`
- `test_ragfilters_to_repo_dict_vacio_si_todo_none`

**`tests/rag/eval/test_metrics.py`**:

- `test_mrr_con_relevante_en_posicion_1` (=1.0)
- `test_mrr_con_relevante_en_posicion_3` (=1/3)
- `test_mrr_sin_relevantes` (=0.0)
- `test_precision_at_k_basico`
- `test_precision_at_k_mayor_que_top_k`
- `test_recall_at_k_basico`
- `test_recall_at_k_relevantes_vacio_retorna_nan` (per sección 7.4)
- `test_ndcg_at_k_basico` (oráculo: sklearn)
- `test_ndcg_at_k_ranking_perfecto_es_1`

**`tests/rag/eval/test_bm25.py`**:

- `test_bm25_index_construye_sin_error`
- `test_bm25_query_devuelve_top_k_ordenado`
- `test_bm25_es_determinista`

### Tests de integración (con DB real)

**`tests/rag/test_integration.py`** — fixture `db_session` con pgvector + seed pequeño de 3-4 noticias:

- `test_retrieve_integracion_end_to_end_con_e5_base` (`@pytest.mark.slow`)
- `test_retrieve_filtra_por_fuente_real`
- `test_retrieve_filtra_por_rango_fechas_real`

### CLI

**`tests/test_cli_search.py`**:

- `test_search_imprime_json_valido` (parsea con `json.loads`)
- `test_search_propaga_filtros_a_retriever` (mock al `Retriever.retrieve`)
- `test_search_query_vacio_sale_codigo_no_cero`
- `test_search_output_text_imprime_titulos_y_distancias`
- `test_search_top_k_invalido_sale_codigo_no_cero`

---

## 9. Cronograma estimado

| Chunk | Tarea | Estimado | Bloqueo |
|---|---|---|---|
| **a** | Módulo `rag/`: `Retriever`, `RAGFilters`, dataclasses, tests unitarios | 3 h | — |
| **b** | CLI `search` con flags + tests | 2 h | a |
| **c** | `eval/metrics.py` (MRR, P@k, Recall@k, nDCG@k) + tests con rankings conocidos | 2 h | — |
| **d** | `eval/bm25.py` baseline + tests | 1.5 h | — |
| **e** | Notebook `evaluacion_retrieval.ipynb` (estructura, cache, factories de embedders) | 2 h | c, d |
| **f** | Armar `rag_eval_set.yaml` borrador (20 queries propuestas) | 1.5 h | — |
| **g** | Sesión con co-directora para anotar `relevant_ids` y validar tipos | 3-4 h | f, agenda co-directora |
| **h** | Correr eval matriz 5 embedders × 20 queries + BM25 (incluye downloads) | 1 h | e, g |
| **i** | Escribir `docs/eval_embedders.md` con tabla + decisión | 1.5 h | h |
| **j** | Escribir `docs/eval_retrieval.md` con tabla + análisis cualitativo | 2 h | h |
| **k** | Si gana otro embedder ≠ e5-base: re-embeber corpus + ajustar configs | 1 h (opcional) | i |
| | **Total** | **~20 h** | |

Distribución sugerida:
- Sem 7 (24-30 may): chunks a, b, c, d, e, f
- Sem 8 (31 may – 6 jun): chunk g con co-directora (bloqueante), después h, i, j
- Sem 9 (7-13 jun): chunk k si aplica + buffer

---

## 10. Definition of Done

- [ ] Paquete `femiscraper/rag/` con `Retriever`, `RAGFilters`, dataclasses, todos los tests unitarios verdes
- [ ] Subcomando CLI `search` con flags + tests verdes
- [ ] Módulo `eval/metrics.py` con MRR, P@k, Recall@k, nDCG@k + tests verdes
- [ ] Módulo `eval/bm25.py` con baseline funcional + tests verdes
- [ ] `data/rag_eval_set.yaml` con 20 queries anotadas (validado con co-directora)
- [ ] `notebooks/evaluacion_retrieval.ipynb` ejecutable end-to-end con cache (< 2 min tras primera corrida)
- [ ] `docs/eval_embedders.md` publicado con tabla comparativa + decisión justificada
- [ ] `docs/eval_retrieval.md` publicado con tabla sistema-vs-BM25 + análisis cualitativo por tipo
- [ ] Si gana embedder ≠ e5-base: corpus re-embebido + configs actualizadas + verificación end-to-end
- [ ] `uv run ruff check femiscraper/rag/ tests/rag/` sin errores
- [ ] `uv run pytest tests/rag/ -v` y `uv run pytest tests/test_cli_search.py -v` todos verdes
- [ ] F4 actualizado en `01 - Projects/Fases TF/F4.md`: chunks D–G marcados como cerrados, modelo definitivo registrado
- [ ] F5 actualizado en `01 - Projects/Fases TF/F5.md`: estado completada, alcance retrieval-only documentado, link a este spec

---

## 11. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Co-directora no disponible para anotar en plazo | Avanzar chunks a–f sin bloquear; armar borrador del eval set para acelerar la sesión cuando esté disponible |
| Modelo ganador tiene dim ≠ 768 | El plan ya contempla re-embeber (chunk k); la pipeline de F4 es idempotente |
| BM25 le gana al semántico en métricas globales | Resultado válido para el informe — análisis cualitativo va a mostrar dónde gana cada uno |
| 20 queries son pocas para significancia estadística | Reportar siempre el N y aclarar en el informe que es eval ilustrativo, no inferencia formal |
| Las queries del eval son sesgadas hacia lo que el sistema sabe responder | Incluir queries "open-ended" y queries de control que sabemos que el corpus NO cubre |

---

## 12. Lo que F5 NO hace (alcance explícito)

- No genera respuestas en lenguaje natural. Eso ocurre en el agente cliente de F6.
- No evalúa calidad de generación (faithfulness, hallucination, citation accuracy). Sólo retrieval.
- No hace re-ranking con cross-encoder. Follow-up si la eval lo justifica.
- No hace chunking sub-artículo. Follow-up si la eval muestra que artículo completo no alcanza.
- No detecta filtros automáticamente desde el query. Flags explícitos.
- No mantiene memoria conversacional ni multi-turn. Stateless por diseño.

---

## 13. Próximo paso

Tras aprobación de este spec: invocar `writing-plans` para generar el plan de implementación chunk a chunk.
