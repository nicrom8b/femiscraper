# RAG Eval Spec

## Purpose

Define las métricas y el baseline BM25 con que se evalúa el retrieval contra el eval set anotado.

## Requirements

### Requirement: mrr calcula el Mean Reciprocal Rank de un solo query
El sistema SHALL implementar `mrr(ranking: Sequence[int], relevantes: Iterable[int]) -> float` en `femiscraper/rag/eval/metrics.py`. SHALL retornar `1/rank` del primer elemento de `ranking` que esté en `relevantes`, o `0.0` si ninguno aparece. SHALL retornar `float('nan')` si `relevantes` está vacío.

#### Scenario: relevante en posición 1
- **WHEN** `mrr([101, 102, 103], {101})`
- **THEN** retorna `1.0`

#### Scenario: relevante en posición 3
- **WHEN** `mrr([101, 102, 103], {103})`
- **THEN** retorna `pytest.approx(1/3)`

#### Scenario: sin relevantes en ranking
- **WHEN** `mrr([101, 102, 103], {999})`
- **THEN** retorna `0.0`

#### Scenario: relevantes vacío retorna nan
- **WHEN** `mrr([101, 102], set())`
- **THEN** retorna `float('nan')`

### Requirement: precision_at_k calcula P@k con relevancia binaria
El sistema SHALL implementar `precision_at_k(ranking, relevantes, k) -> float`. SHALL calcular `|relevantes ∩ top_k| / k`. SHALL retornar `nan` si `relevantes` vacío. SHALL levantar `ValueError` si `k <= 0`.

#### Scenario: basic P@k
- **WHEN** `precision_at_k([101, 102, 103, 104, 105], {101, 103}, k=5)`
- **THEN** retorna `pytest.approx(2/5)`

#### Scenario: k mayor que el ranking divide por k de todos modos
- **WHEN** `precision_at_k([101, 102], {101}, k=5)`
- **THEN** retorna `pytest.approx(1/5)`

#### Scenario: k inválido lanza error
- **WHEN** `precision_at_k([101], {101}, k=0)`
- **THEN** lanza `ValueError`

### Requirement: recall_at_k calcula R@k con relevancia binaria
El sistema SHALL implementar `recall_at_k(ranking, relevantes, k) -> float`. SHALL calcular `|relevantes ∩ top_k| / |relevantes|`. SHALL retornar `nan` si `relevantes` vacío. SHALL levantar `ValueError` si `k <= 0`.

#### Scenario: recall básico
- **WHEN** `recall_at_k([101, 102, 103], {101, 102, 999}, k=3)`
- **THEN** retorna `pytest.approx(2/3)`

#### Scenario: todos recuperados
- **WHEN** `recall_at_k([101, 102, 103], {101, 102}, k=3)`
- **THEN** retorna `1.0`

#### Scenario: relevantes vacío retorna nan
- **WHEN** `recall_at_k([101], set(), k=1)`
- **THEN** retorna `float('nan')`

### Requirement: ndcg_at_k calcula nDCG@k con relevancia binaria
El sistema SHALL implementar `ndcg_at_k(ranking, relevantes, k) -> float` usando `DCG@k = sum(1/log2(i+1))` para posiciones 1-based e `IDCG@k` del ranking ideal. SHALL retornar `nan` si `relevantes` vacío. SHALL levantar `ValueError` si `k <= 0`.

#### Scenario: ranking perfecto es 1.0
- **WHEN** `ndcg_at_k([101, 102, 999], {101, 102}, k=3)`
- **THEN** retorna `pytest.approx(1.0)`

#### Scenario: ningún relevante es 0.0
- **WHEN** `ndcg_at_k([201, 202, 203], {101, 102}, k=3)`
- **THEN** retorna `0.0`

#### Scenario: relevante en posición 2
- **WHEN** `ndcg_at_k([101, 102, 103], {102}, k=3)`
- **THEN** retorna `pytest.approx(1/math.log2(3))`

### Requirement: BM25Index provee baseline lexical sobre el corpus
El sistema SHALL implementar `BM25Index` en `femiscraper/rag/eval/bm25.py`. El constructor SHALL aceptar `corpus: Sequence[tuple[int, str]]` (pares `(id, texto)`). SHALL exponer `query(text: str, top_k: int) -> list[tuple[int, float]]` retornando pares `(id, score)` ordenados por score descendente. SHALL levantar `ValueError` si `text` está vacío o sólo whitespace.

#### Scenario: construye sin error
- **WHEN** `BM25Index([(1, "femicidio en Jujuy"), (2, "choque en ruta 9")])`
- **THEN** `idx.size == 2`

#### Scenario: query devuelve docs relevantes al tope
- **WHEN** `idx.query("femicidio", top_k=3)` sobre un corpus con 2 docs que contienen la palabra
- **THEN** esos 2 docs están entre los top-3 resultados

#### Scenario: query es determinista
- **WHEN** se llama `idx.query("femicidio", top_k=5)` dos veces
- **THEN** los resultados son idénticos

#### Scenario: query vacío lanza error
- **WHEN** `idx.query("", top_k=3)`
- **THEN** lanza `ValueError`

### Requirement: load_eval_set carga el eval set YAML con validación
El sistema SHALL implementar `load_eval_set(path: Path) -> list[QueryAnnotation]` en `femiscraper/rag/eval/eval_set.py`. `QueryAnnotation` SHALL ser un dataclass frozen con `id: str`, `tipo: str`, `query: str`, `relevant_ids: frozenset[int]`, `notas: str | None`. SHALL levantar `FileNotFoundError` si el archivo no existe, `ValueError` si hay ids duplicados, y `KeyError` si faltan campos obligatorios.

#### Scenario: carga correcta de 2 queries
- **WHEN** YAML con 2 entradas válidas (id, tipo, query, relevant_ids)
- **THEN** retorna lista de 2 `QueryAnnotation` con los campos correctos

#### Scenario: archivo inexistente lanza FileNotFoundError
- **WHEN** `load_eval_set(Path("/tmp/no_existe.yaml"))`
- **THEN** lanza `FileNotFoundError`

#### Scenario: ids duplicados lanzan ValueError
- **WHEN** YAML con dos entradas con `id: q01`
- **THEN** lanza `ValueError` con "duplicad" en el mensaje

#### Scenario: campos faltantes lanzan error
- **WHEN** YAML con entrada sin `relevant_ids`
- **THEN** lanza `KeyError`, `TypeError` o `ValueError`
