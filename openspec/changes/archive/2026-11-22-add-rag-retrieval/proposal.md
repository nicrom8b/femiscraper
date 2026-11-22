## Why

F4 pobló el corpus con embeddings; ahora se necesita el módulo de retrieval que los consume para devolver los artículos más relevantes dado un query en lenguaje natural. Sin este módulo no existe interfaz consultable para los datos — F6 (MCP) queda bloqueado y el corpus no tiene valor operativo. Además, F4 dejó pendiente la evaluación comparativa de los 5 embedders, que requiere las mismas métricas de IR que F5 necesita de todas formas: implementar ambos juntos evita duplicar el eval set y la sesión de anotación con la co-directora.

## What Changes

- Nuevo paquete `femiscraper/rag/` con `Retriever`, `RAGFilters` (dataclass frozen), dataclasses `RetrievedDoc` y `RetrievalResult`.
- Nuevo sub-paquete `femiscraper/rag/eval/` con métricas IR (`mrr`, `precision_at_k`, `recall_at_k`, `ndcg_at_k`), baseline BM25 (`BM25Index`) y loader del eval set YAML.
- Nuevo subcomando CLI `search` con flags `--top-k`, `--fuente`, `--clasificacion`, `--fecha-desde`, `--fecha-hasta`, `--model`, `--output json|text`.
- Extensión de `buscar_por_similitud` para aceptar listas en `clasificacion` y `fuente` (backwards-compatible con scalar).
- Dependencias nuevas: `pyyaml`, `rank-bm25`; optional-dep `jupyter` para el notebook.
- Nuevo dataset de evaluación: `data/rag_eval_set.yaml` — 20 queries anotadas con la co-directora (7 tipos temáticos).
- Notebook `notebooks/evaluacion_retrieval.ipynb` que corre la matriz 5 embedders × 20 queries + BM25 y genera `docs/eval_embedders.md` y `docs/eval_retrieval.md`.

## Capabilities

### New Capabilities

- `rag-retrieval`: `Retriever`, `RAGFilters`, `RetrievedDoc`, `RetrievalResult` — contrato público del módulo de retrieval semántico.
- `rag-eval`: métricas IR (`mrr`, `precision_at_k`, `recall_at_k`, `ndcg_at_k`), baseline `BM25Index`, loader `load_eval_set`, eval set YAML.

### Modified Capabilities

- `cli`: agrega subcomando `search` con flags de query, filtros y output format.
- `storage`: extiende `buscar_por_similitud` para aceptar listas en `clasificacion` y `fuente`.

## Impact

- **Código nuevo**: `femiscraper/rag/` (~300 líneas), `tests/rag/` (~250 líneas), `data/rag_eval_set.yaml`, `notebooks/evaluacion_retrieval.ipynb`
- **Modificado**: `femiscraper/main.py` (subcomando `search`), `femiscraper/storage/repository.py` (`buscar_por_similitud`), `pyproject.toml` (deps), `.gitignore`
- **Sin migraciones Alembic** — no hay cambios de schema
- **F6 (MCP)** queda desbloqueado tras completar este change
- **F4 pendiente** (eval comparativo de embedders) se cierra con los milestones 18–19 de este change
