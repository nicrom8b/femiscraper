# F5 Retrieval + Eval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implementar el módulo de retrieval `femiscraper/rag/`, el subcomando CLI `search`, y el sistema de evaluación que cierra F4 (5 embedders) y F5 (sistema vs BM25) con un único eval set anotado por la co-directora.

**Architecture:** Módulo `femiscraper/rag/` con `Retriever` (embed query + buscar_por_similitud + scoring), `RAGFilters` (dataclass), y sub-paquete `eval/` con métricas IR y baseline BM25. CLI `search` para tests manuales y para que F6/MCP consuma. Notebook ejecuta la matriz 5 embedders × 20 queries y genera dos `.md` para el informe.

**Tech Stack:** Python 3.13 · pgvector · sentence-transformers · rank-bm25 · pytest · uv · Alembic (sin migraciones nuevas).

**Spec base:** [`docs/superpowers/specs/2026-05-25-f5-retrieval-eval-design.md`](../specs/2026-05-25-f5-retrieval-eval-design.md)

---

## File Structure

### Creados nuevos

- `femiscraper/rag/__init__.py` — paquete vacío
- `femiscraper/rag/filters.py` — `RAGFilters` dataclass
- `femiscraper/rag/retriever.py` — `Retriever`, `RetrievedDoc`, `RetrievalResult`
- `femiscraper/rag/eval/__init__.py` — paquete vacío
- `femiscraper/rag/eval/metrics.py` — `mrr`, `precision_at_k`, `recall_at_k`, `ndcg_at_k`
- `femiscraper/rag/eval/bm25.py` — `BM25Index(corpus).query(text, top_k)`
- `femiscraper/rag/eval/eval_set.py` — loader de `data/rag_eval_set.yaml`
- `tests/rag/__init__.py` — vacío
- `tests/rag/test_filters.py`
- `tests/rag/test_retriever.py`
- `tests/rag/test_integration.py` — `@pytest.mark.slow` + DB real
- `tests/rag/eval/__init__.py` — vacío
- `tests/rag/eval/test_metrics.py`
- `tests/rag/eval/test_bm25.py`
- `tests/rag/eval/test_eval_set.py`
- `tests/test_cli_search.py`
- `data/rag_eval_set.yaml` — borrador con 20 queries
- `notebooks/evaluacion_retrieval.ipynb` — scaffold

### Modificados

- `femiscraper/main.py` — agregar subcomando `search`
- `femiscraper/storage/repository.py` — extender `buscar_por_similitud` para aceptar listas en `clasificacion` y `fuente`
- `tests/storage/test_repository.py` — tests de la extensión
- `pyproject.toml` — agregar `pyyaml`, `rank-bm25` a deps; `jupyter` al optional-deps `eval`

### Generados manualmente más adelante (chunks g–k)

- `data/rag_eval_set.yaml` — versión final con anotaciones de co-directora
- `notebooks/cache/eval_embeddings/<modelo>.npy` — cache de vectores (gitignored)
- `docs/eval_embedders.md` — output del informe (cierra F4)
- `docs/eval_retrieval.md` — output del informe (F5)

---

## Tarea 1 — Skeleton de paquetes y dependencias

**Files:**
- Create: `femiscraper/rag/__init__.py`, `femiscraper/rag/eval/__init__.py`
- Create: `tests/rag/__init__.py`, `tests/rag/eval/__init__.py`
- Modify: `pyproject.toml`
- Modify: `.gitignore`

- [ ] **Step 1.1: Crear los `__init__.py` vacíos**

```bash
mkdir -p femiscraper/rag/eval tests/rag/eval
touch femiscraper/rag/__init__.py femiscraper/rag/eval/__init__.py
touch tests/rag/__init__.py tests/rag/eval/__init__.py
```

- [ ] **Step 1.2: Agregar dependencias con uv**

```bash
uv add pyyaml rank-bm25
uv add --optional eval jupyter
```

- [ ] **Step 1.3: Agregar cache de notebooks al `.gitignore`**

Append al final de `.gitignore`:

```
notebooks/cache/
```

- [ ] **Step 1.4: Verificar imports**

```bash
uv run python -c "import yaml, rank_bm25; print(yaml.__version__, rank_bm25.__name__)"
```

Expected: imprime versión de pyyaml y `rank_bm25`.

- [ ] **Step 1.5: Commit**

```bash
git add femiscraper/rag tests/rag pyproject.toml uv.lock .gitignore
git commit -m "chore(f5): skeleton de paquete rag/ + dependencias pyyaml/rank-bm25/jupyter"
```

---

## Tarea 2 — `RAGFilters` dataclass

**Files:**
- Create: `femiscraper/rag/filters.py`
- Create: `tests/rag/test_filters.py`

- [ ] **Step 2.1: Test — fecha_desde > fecha_hasta falla**

Crear `tests/rag/test_filters.py`:

```python
from datetime import date

import pytest

from femiscraper.rag.filters import CLASIFICACIONES_VALIDAS, RAGFilters


def test_ragfilters_fecha_desde_mayor_que_hasta_levanta_error():
    with pytest.raises(ValueError, match="fecha_desde"):
        RAGFilters(fecha_desde=date(2026, 5, 1), fecha_hasta=date(2026, 4, 1))


def test_ragfilters_clasificacion_invalida_levanta_error():
    with pytest.raises(ValueError, match="clasificaciones invalidas"):
        RAGFilters(clasificacion=["femicidio", "foo"])


def test_ragfilters_clasificaciones_validas_aceptadas():
    f = RAGFilters(clasificacion=sorted(CLASIFICACIONES_VALIDAS))
    assert set(f.clasificacion) == CLASIFICACIONES_VALIDAS


def test_ragfilters_to_repo_dict_omite_keys_none():
    f = RAGFilters(fuente=["todojujuy"], fecha_desde=date(2025, 1, 1))
    d = f.to_repo_dict()
    assert d == {"fuente": ["todojujuy"], "fecha_desde": date(2025, 1, 1)}


def test_ragfilters_to_repo_dict_vacio_cuando_todo_none():
    f = RAGFilters()
    assert f.to_repo_dict() == {}


def test_ragfilters_frozen_no_permite_mutacion():
    f = RAGFilters(fuente=["todojujuy"])
    with pytest.raises(Exception):
        f.fuente = ["pregon"]  # type: ignore[misc]
```

- [ ] **Step 2.2: Correr tests — deben fallar por import**

```bash
uv run pytest tests/rag/test_filters.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'femiscraper.rag.filters'`.

- [ ] **Step 2.3: Implementar `filters.py`**

Crear `femiscraper/rag/filters.py`:

```python
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Sequence

CLASIFICACIONES_VALIDAS: frozenset[str] = frozenset(
    {"femicidio", "tentativa", "irrelevante", "sin_clasificar"}
)


@dataclass(frozen=True)
class RAGFilters:
    clasificacion: Sequence[str] | None = None
    fuente: Sequence[str] | None = None
    fecha_desde: date | None = None
    fecha_hasta: date | None = None

    def __post_init__(self) -> None:
        if self.fecha_desde and self.fecha_hasta and self.fecha_desde > self.fecha_hasta:
            raise ValueError(
                f"fecha_desde {self.fecha_desde} > fecha_hasta {self.fecha_hasta}"
            )
        if self.clasificacion is not None:
            invalidas = set(self.clasificacion) - CLASIFICACIONES_VALIDAS
            if invalidas:
                raise ValueError(
                    f"clasificaciones invalidas: {sorted(invalidas)}; "
                    f"validas: {sorted(CLASIFICACIONES_VALIDAS)}"
                )

    def to_repo_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}
```

- [ ] **Step 2.4: Correr tests — pasan todos**

```bash
uv run pytest tests/rag/test_filters.py -v
```

Expected: 6 passed.

- [ ] **Step 2.5: Lint**

```bash
uv run ruff check femiscraper/rag/filters.py tests/rag/test_filters.py
```

Expected: sin errores.

- [ ] **Step 2.6: Commit**

```bash
git add femiscraper/rag/filters.py tests/rag/test_filters.py
git commit -m "feat(f5): RAGFilters dataclass con validaciones y serializacion a dict"
```

---

## Tarea 3 — Extender `buscar_por_similitud` para aceptar listas

`RAGFilters` permite multi-valor (`clasificacion=['femicidio','tentativa']`). El método actual sólo acepta scalar. Extender para soportar lista (backwards-compatible).

**Files:**
- Modify: `femiscraper/storage/repository.py:120-142`
- Modify: `tests/storage/test_repository.py`

- [ ] **Step 3.1: Test — filtro `clasificacion` como lista**

Agregar a `tests/storage/test_repository.py` (al final del archivo, antes del último cierre):

```python
def test_buscar_por_similitud_filtro_clasificacion_lista(db_session):
    """clasificacion puede ser str (legacy) o list[str] (multi-valor)."""
    from femiscraper.storage.repository import NoticiaRepository

    repo = NoticiaRepository(db_session)
    # Asumiendo que el fixture seed tiene noticias de varias clasificaciones
    # con embeddings poblados (fake vector de 768).
    vec = [0.0] * 768

    resultados_list = repo.buscar_por_similitud(
        vec, top_k=10, filtros={"clasificacion": ["femicidio", "tentativa"]}
    )
    clasificaciones = {n.clasificacion for n, _ in resultados_list}
    assert clasificaciones <= {"femicidio", "tentativa"}


def test_buscar_por_similitud_filtro_fuente_lista(db_session):
    from femiscraper.storage.repository import NoticiaRepository

    repo = NoticiaRepository(db_session)
    vec = [0.0] * 768

    resultados = repo.buscar_por_similitud(
        vec, top_k=10, filtros={"fuente": ["todojujuy", "pregon"]}
    )
    fuentes = {n.fuente for n, _ in resultados}
    assert fuentes <= {"todojujuy", "pregon"}
```

- [ ] **Step 3.2: Correr tests — deben fallar**

```bash
uv run pytest tests/storage/test_repository.py::test_buscar_por_similitud_filtro_clasificacion_lista tests/storage/test_repository.py::test_buscar_por_similitud_filtro_fuente_lista -v
```

Expected: FAIL (algunas filas no se filtran correctamente porque `==` con lista no devuelve nada).

- [ ] **Step 3.3: Modificar `buscar_por_similitud`**

En `femiscraper/storage/repository.py`, reemplazar el bloque actual:

```python
        if filtros:
            if "clasificacion" in filtros:
                stmt = stmt.where(Noticia.clasificacion == filtros["clasificacion"])
            if "fuente" in filtros:
                stmt = stmt.where(Noticia.fuente == filtros["fuente"])
            if "fecha_desde" in filtros:
                stmt = stmt.where(Noticia.fecha >= filtros["fecha_desde"])
            if "fecha_hasta" in filtros:
                stmt = stmt.where(Noticia.fecha <= filtros["fecha_hasta"])
```

por:

```python
        if filtros:
            if "clasificacion" in filtros:
                val = filtros["clasificacion"]
                if isinstance(val, (list, tuple, set, frozenset)):
                    stmt = stmt.where(Noticia.clasificacion.in_(list(val)))
                else:
                    stmt = stmt.where(Noticia.clasificacion == val)
            if "fuente" in filtros:
                val = filtros["fuente"]
                if isinstance(val, (list, tuple, set, frozenset)):
                    stmt = stmt.where(Noticia.fuente.in_(list(val)))
                else:
                    stmt = stmt.where(Noticia.fuente == val)
            if "fecha_desde" in filtros:
                stmt = stmt.where(Noticia.fecha >= filtros["fecha_desde"])
            if "fecha_hasta" in filtros:
                stmt = stmt.where(Noticia.fecha <= filtros["fecha_hasta"])
```

- [ ] **Step 3.4: Correr toda la suite del repo**

```bash
uv run pytest tests/storage/test_repository.py -v
```

Expected: todos los tests pasan (los nuevos + los anteriores siguen verdes).

- [ ] **Step 3.5: Commit**

```bash
git add femiscraper/storage/repository.py tests/storage/test_repository.py
git commit -m "feat(storage): buscar_por_similitud acepta listas en clasificacion y fuente"
```

---

## Tarea 4 — `Retriever`, `RetrievedDoc`, `RetrievalResult`

**Files:**
- Create: `femiscraper/rag/retriever.py`
- Create: `tests/rag/test_retriever.py`

- [ ] **Step 4.1: Test del Retriever con FakeEmbedder y repo mockeado**

Crear `tests/rag/test_retriever.py`:

```python
from datetime import date
from unittest.mock import MagicMock

import pytest

from femiscraper.rag.filters import RAGFilters
from femiscraper.rag.retriever import (
    MAX_TOP_K,
    RetrievalResult,
    RetrievedDoc,
    Retriever,
)


class _StubEmbedder:
    name = "stub-embedder"
    name_safe = "stub_embedder"
    dim = 768

    def embed_query(self, query: str) -> list[float]:
        return [0.0] * self.dim


def _make_noticia(id: int, fuente: str = "todojujuy", titulo: str = "T"):
    n = MagicMock()
    n.id = id
    n.fuente = fuente
    n.titulo = titulo
    return n


def test_retriever_constructor_top_k_invalido_levanta_error():
    embedder = _StubEmbedder()
    repo = MagicMock()
    with pytest.raises(ValueError, match="top_k"):
        Retriever(embedder, repo, top_k=0)
    with pytest.raises(ValueError, match="top_k"):
        Retriever(embedder, repo, top_k=MAX_TOP_K + 1)


def test_retrieve_query_vacio_levanta_error():
    r = Retriever(_StubEmbedder(), MagicMock(), top_k=5)
    with pytest.raises(ValueError, match="query"):
        r.retrieve("")
    with pytest.raises(ValueError, match="query"):
        r.retrieve("   ")


def test_retrieve_devuelve_top_k_ordenado_y_rank_1_based():
    embedder = _StubEmbedder()
    repo = MagicMock()
    repo.buscar_por_similitud.return_value = [
        (_make_noticia(1), 0.10),
        (_make_noticia(2), 0.20),
        (_make_noticia(3), 0.30),
    ]
    r = Retriever(embedder, repo, top_k=3)

    result = r.retrieve("una query")

    assert isinstance(result, RetrievalResult)
    assert len(result.docs) == 3
    assert [d.rank for d in result.docs] == [1, 2, 3]
    assert [d.distancia for d in result.docs] == [0.10, 0.20, 0.30]
    assert all(isinstance(d, RetrievedDoc) for d in result.docs)


def test_retrieve_propaga_filtros_al_repo():
    embedder = _StubEmbedder()
    repo = MagicMock()
    repo.buscar_por_similitud.return_value = []
    r = Retriever(embedder, repo, top_k=5)
    filtros = RAGFilters(fuente=["todojujuy"], fecha_desde=date(2025, 1, 1))

    r.retrieve("query", filtros=filtros)

    args, kwargs = repo.buscar_por_similitud.call_args
    assert kwargs["top_k"] == 5
    assert kwargs["filtros"] == {
        "fuente": ["todojujuy"],
        "fecha_desde": date(2025, 1, 1),
    }


def test_retrieve_pasa_filtros_none_al_repo_cuando_ragfilters_vacio():
    embedder = _StubEmbedder()
    repo = MagicMock()
    repo.buscar_por_similitud.return_value = []
    r = Retriever(embedder, repo, top_k=5)

    r.retrieve("query")  # sin filtros

    kwargs = repo.buscar_por_similitud.call_args.kwargs
    assert kwargs["filtros"] is None


def test_retrieve_devuelve_lista_vacia_si_no_hay_matches():
    embedder = _StubEmbedder()
    repo = MagicMock()
    repo.buscar_por_similitud.return_value = []
    r = Retriever(embedder, repo, top_k=5)

    result = r.retrieve("query sin matches")

    assert result.docs == []
    assert result.duracion_ms >= 0


def test_retrieve_metadata_completa():
    embedder = _StubEmbedder()
    repo = MagicMock()
    repo.buscar_por_similitud.return_value = []
    r = Retriever(embedder, repo, top_k=5)

    result = r.retrieve("hola")

    assert result.query == "hola"
    assert result.embedder_model == "stub-embedder"
    assert result.duracion_ms >= 0
    assert isinstance(result.filtros, RAGFilters)
```

- [ ] **Step 4.2: Correr tests — deben fallar por import**

```bash
uv run pytest tests/rag/test_retriever.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'femiscraper.rag.retriever'`.

- [ ] **Step 4.3: Implementar `retriever.py`**

Crear `femiscraper/rag/retriever.py`:

```python
import logging
from dataclasses import dataclass
from time import monotonic_ns

from femiscraper.embeddings.embedder import Embedder
from femiscraper.rag.filters import RAGFilters
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository

logger = logging.getLogger(__name__)

MAX_TOP_K = 100


@dataclass
class RetrievedDoc:
    noticia: Noticia
    distancia: float
    rank: int  # 1-based


@dataclass
class RetrievalResult:
    docs: list[RetrievedDoc]
    query: str
    embedder_model: str
    filtros: RAGFilters
    duracion_ms: int


class Retriever:
    def __init__(
        self,
        embedder: Embedder,
        repo: NoticiaRepository,
        top_k: int = 5,
    ) -> None:
        if top_k <= 0 or top_k > MAX_TOP_K:
            raise ValueError(
                f"top_k debe estar en [1, {MAX_TOP_K}]; recibido {top_k}"
            )
        self._embedder = embedder
        self._repo = repo
        self._top_k = top_k

    def retrieve(
        self,
        query: str,
        filtros: RAGFilters | None = None,
    ) -> RetrievalResult:
        if not query or not query.strip():
            raise ValueError("query no puede estar vacio")

        filtros = filtros or RAGFilters()
        repo_filtros = filtros.to_repo_dict() or None

        t0 = monotonic_ns()
        vec = self._embedder.embed_query(query)
        rows = self._repo.buscar_por_similitud(
            vec, top_k=self._top_k, filtros=repo_filtros
        )
        docs = [
            RetrievedDoc(noticia=n, distancia=d, rank=i + 1)
            for i, (n, d) in enumerate(rows)
        ]
        duracion_ms = (monotonic_ns() - t0) // 1_000_000

        logger.info(
            "retrieve query=%r top_k=%d filtros=%s duracion_ms=%d n_docs=%d",
            query,
            self._top_k,
            repo_filtros,
            duracion_ms,
            len(docs),
        )
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "retrieve docs ids=%s distancias=%s",
                [d.noticia.id for d in docs],
                [d.distancia for d in docs],
            )

        return RetrievalResult(
            docs=docs,
            query=query,
            embedder_model=self._embedder.name,
            filtros=filtros,
            duracion_ms=duracion_ms,
        )
```

- [ ] **Step 4.4: Correr tests del retriever — todos pasan**

```bash
uv run pytest tests/rag/test_retriever.py -v
```

Expected: 7 passed.

- [ ] **Step 4.5: Lint**

```bash
uv run ruff check femiscraper/rag/retriever.py tests/rag/test_retriever.py
```

Expected: sin errores.

- [ ] **Step 4.6: Commit**

```bash
git add femiscraper/rag/retriever.py tests/rag/test_retriever.py
git commit -m "feat(f5): Retriever, RetrievedDoc, RetrievalResult"
```

---

## Tarea 5 — Subcomando CLI `search`

**Files:**
- Modify: `femiscraper/main.py`
- Create: `tests/test_cli_search.py`

- [ ] **Step 5.1: Tests del CLI**

Crear `tests/test_cli_search.py`:

```python
import json
import subprocess
import sys
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from femiscraper.rag.filters import RAGFilters
from femiscraper.rag.retriever import RetrievalResult, RetrievedDoc


def _mk_noticia(id, fuente, titulo, fecha, url, contenido):
    n = MagicMock()
    n.id = id
    n.fuente = fuente
    n.titulo = titulo
    n.fecha = fecha
    n.url = url
    n.contenido = contenido
    return n


@pytest.fixture
def fake_result():
    return RetrievalResult(
        docs=[
            RetrievedDoc(
                noticia=_mk_noticia(
                    1, "todojujuy", "Caso La Quiaca",
                    date(2025, 5, 12), "https://x", "Una mujer..."
                ),
                distancia=0.12,
                rank=1,
            ),
        ],
        query="femicidio en La Quiaca",
        embedder_model="intfloat/multilingual-e5-base",
        filtros=RAGFilters(fuente=["todojujuy"]),
        duracion_ms=87,
    )


def test_search_imprime_json_valido(capsys, fake_result):
    from femiscraper.main import cmd_search

    args = MagicMock(
        query="femicidio en La Quiaca",
        top_k=5,
        fuente=["todojujuy"],
        clasificacion=None,
        fecha_desde=None,
        fecha_hasta=None,
        output="json",
        model=None,
    )
    with patch("femiscraper.main._build_retriever") as m_build:
        m_build.return_value.retrieve.return_value = fake_result
        cmd_search(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["query"] == "femicidio en La Quiaca"
    assert data["embedder_model"] == "intfloat/multilingual-e5-base"
    assert data["duracion_ms"] == 87
    assert data["docs"][0]["rank"] == 1
    assert data["docs"][0]["id"] == 1
    assert data["docs"][0]["fuente"] == "todojujuy"
    assert data["docs"][0]["fecha"] == "2025-05-12"


def test_search_output_text_imprime_titulos_y_distancias(capsys, fake_result):
    from femiscraper.main import cmd_search

    args = MagicMock(
        query="femicidio en La Quiaca",
        top_k=5,
        fuente=["todojujuy"],
        clasificacion=None,
        fecha_desde=None,
        fecha_hasta=None,
        output="text",
        model=None,
    )
    with patch("femiscraper.main._build_retriever") as m_build:
        m_build.return_value.retrieve.return_value = fake_result
        cmd_search(args)
    out = capsys.readouterr().out
    assert "Caso La Quiaca" in out
    assert "0.12" in out or "0.1200" in out
    assert "todojujuy" in out


def test_search_propaga_filtros_a_retriever(fake_result):
    from femiscraper.main import cmd_search

    args = MagicMock(
        query="x",
        top_k=3,
        fuente=["pregon"],
        clasificacion=["femicidio"],
        fecha_desde="2025-01-01",
        fecha_hasta="2025-12-31",
        output="json",
        model=None,
    )
    with patch("femiscraper.main._build_retriever") as m_build:
        m_build.return_value.retrieve.return_value = fake_result
        cmd_search(args)
    call_kwargs = m_build.return_value.retrieve.call_args.kwargs
    filtros = call_kwargs["filtros"]
    assert filtros.fuente == ["pregon"]
    assert filtros.clasificacion == ["femicidio"]
    assert filtros.fecha_desde == date(2025, 1, 1)
    assert filtros.fecha_hasta == date(2025, 12, 31)


def test_search_query_vacio_sale_codigo_no_cero():
    result = subprocess.run(
        [sys.executable, "-m", "femiscraper.main", "search", ""],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0


def test_search_top_k_invalido_sale_codigo_no_cero():
    result = subprocess.run(
        [sys.executable, "-m", "femiscraper.main", "search", "x", "--top-k", "0"],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
```

- [ ] **Step 5.2: Correr tests — deben fallar (subcomando inexistente)**

```bash
uv run pytest tests/test_cli_search.py -v
```

Expected: FAIL — el subcomando `search` no existe y `cmd_search` no se puede importar.

- [ ] **Step 5.3: Agregar el subcomando a `main.py`**

En `femiscraper/main.py`, agregar el handler `cmd_search` antes de `def cmd_stats`:

```python
def _build_retriever(model: str | None, top_k: int):
    """Helper para construir Retriever (testeable via patch)."""
    from femiscraper.rag.retriever import Retriever

    modelo = model or settings.EMBEDDING_MODEL
    if modelo not in _EMBEDDER_FACTORIES:
        modelos_str = ", ".join(sorted(_EMBEDDER_FACTORIES))
        print(
            f"Modelo desconocido: '{modelo}'. Soportados: {modelos_str}",
            file=sys.stderr,
        )
        sys.exit(1)
    embedder = _EMBEDDER_FACTORIES[modelo]()
    session = SessionLocal()
    repo = NoticiaRepository(session)
    return Retriever(embedder, repo, top_k=top_k)


def cmd_search(args: argparse.Namespace) -> None:
    from datetime import date as _date

    from femiscraper.rag.filters import RAGFilters

    if not args.query or not args.query.strip():
        print("ERROR: query no puede estar vacio", file=sys.stderr)
        sys.exit(1)

    def _parse_date(s):
        if s is None:
            return None
        if isinstance(s, _date):
            return s
        return _date.fromisoformat(s)

    try:
        filtros = RAGFilters(
            clasificacion=args.clasificacion if args.clasificacion else None,
            fuente=args.fuente if args.fuente else None,
            fecha_desde=_parse_date(args.fecha_desde),
            fecha_hasta=_parse_date(args.fecha_hasta),
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    try:
        retriever = _build_retriever(args.model, args.top_k)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    try:
        result = retriever.retrieve(args.query, filtros=filtros)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.output == "json":
        import json as _json

        payload = {
            "query": result.query,
            "embedder_model": result.embedder_model,
            "duracion_ms": result.duracion_ms,
            "filtros": {
                k: ([str(x) for x in v] if isinstance(v, (list, tuple)) else str(v))
                for k, v in result.filtros.to_repo_dict().items()
            },
            "docs": [
                {
                    "rank": d.rank,
                    "id": d.noticia.id,
                    "titulo": d.noticia.titulo,
                    "fuente": d.noticia.fuente,
                    "fecha": str(d.noticia.fecha),
                    "url": d.noticia.url,
                    "distancia": d.distancia,
                    "contenido": d.noticia.contenido,
                }
                for d in result.docs
            ],
        }
        print(_json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(
            f'Query: "{result.query}"  '
            f"({len(result.docs)} resultados en {result.duracion_ms} ms, "
            f"modelo: {result.embedder_model})"
        )
        for d in result.docs:
            titulo = (d.noticia.titulo or "")[:80]
            print(
                f"  [{d.rank}] ({d.distancia:.4f}) "
                f"{d.noticia.fuente:<15} {d.noticia.fecha} | {titulo}"
            )
```

Y dentro de `main()`, agregar el subparser después del `p_embed`:

```python
    p_search = sub.add_parser("search", help="Buscar noticias por similitud semantica")
    p_search.add_argument("query", help="Texto de la consulta")
    p_search.add_argument("--top-k", type=int, default=5, dest="top_k", help="Cantidad de resultados (default: %(default)s)")
    p_search.add_argument("--fuente", action="append", default=None, help="Filtrar por fuente (repetible)")
    p_search.add_argument("--clasificacion", action="append", default=None, help="Filtrar por clasificacion (repetible)")
    p_search.add_argument("--fecha-desde", dest="fecha_desde", default=None, help="Fecha desde (YYYY-MM-DD)")
    p_search.add_argument("--fecha-hasta", dest="fecha_hasta", default=None, help="Fecha hasta (YYYY-MM-DD)")
    p_search.add_argument("--model", default=None, help="Modelo embedder (default: settings.EMBEDDING_MODEL)")
    p_search.add_argument("--output", choices=["json", "text"], default="json", help="Formato de salida (default: %(default)s)")
    p_search.set_defaults(func=cmd_search)
```

- [ ] **Step 5.4: Correr tests — todos pasan**

```bash
uv run pytest tests/test_cli_search.py -v
```

Expected: 5 passed.

- [ ] **Step 5.5: Smoke test manual (subcomando carga, --help funciona)**

```bash
uv run python -m femiscraper.main search --help
```

Expected: muestra la ayuda del subcomando con todos los flags.

- [ ] **Step 5.6: Lint**

```bash
uv run ruff check femiscraper/main.py tests/test_cli_search.py
```

Expected: sin errores.

- [ ] **Step 5.7: Commit**

```bash
git add femiscraper/main.py tests/test_cli_search.py
git commit -m "feat(f5): subcomando CLI search con flags y output json/text"
```

---

## Tarea 6 — Métricas IR: `mrr`

**Files:**
- Create: `femiscraper/rag/eval/metrics.py` (incremental — esta tarea crea sólo MRR)
- Create: `tests/rag/eval/test_metrics.py`

- [ ] **Step 6.1: Tests de MRR**

Crear `tests/rag/eval/test_metrics.py`:

```python
import pytest

from femiscraper.rag.eval.metrics import mrr


def test_mrr_relevante_en_posicion_1():
    ranking = [101, 102, 103]
    relevantes = {101}
    assert mrr(ranking, relevantes) == 1.0


def test_mrr_relevante_en_posicion_3():
    ranking = [101, 102, 103]
    relevantes = {103}
    assert mrr(ranking, relevantes) == pytest.approx(1 / 3)


def test_mrr_sin_relevantes_en_ranking():
    ranking = [101, 102, 103]
    relevantes = {999}
    assert mrr(ranking, relevantes) == 0.0


def test_mrr_relevantes_vacio_retorna_nan():
    import math
    ranking = [101, 102]
    relevantes = set()
    assert math.isnan(mrr(ranking, relevantes))


def test_mrr_primer_match_es_el_que_cuenta():
    ranking = [101, 102, 103]
    relevantes = {102, 103}
    assert mrr(ranking, relevantes) == pytest.approx(1 / 2)
```

- [ ] **Step 6.2: Correr tests — fallan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 6.3: Implementar `mrr`**

Crear `femiscraper/rag/eval/metrics.py`:

```python
import math
from collections.abc import Iterable, Sequence


def mrr(ranking: Sequence[int], relevantes: Iterable[int]) -> float:
    """Mean Reciprocal Rank de un solo query.

    - ranking: lista de ids en orden de relevancia decreciente.
    - relevantes: conjunto de ids relevantes.

    Retorna 1/rank del primer relevante encontrado, o 0.0 si no aparece.
    Retorna nan si relevantes esta vacio.
    """
    relevantes_set = set(relevantes)
    if not relevantes_set:
        return math.nan
    for i, id_ in enumerate(ranking, start=1):
        if id_ in relevantes_set:
            return 1.0 / i
    return 0.0
```

- [ ] **Step 6.4: Correr tests — pasan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

Expected: 5 passed.

- [ ] **Step 6.5: Commit**

```bash
git add femiscraper/rag/eval/metrics.py tests/rag/eval/test_metrics.py
git commit -m "feat(f5): mrr en eval/metrics"
```

---

## Tarea 7 — Métricas IR: `precision_at_k`

**Files:**
- Modify: `femiscraper/rag/eval/metrics.py`
- Modify: `tests/rag/eval/test_metrics.py`

- [ ] **Step 7.1: Agregar tests de precision_at_k**

Agregar al final de `tests/rag/eval/test_metrics.py`:

```python
from femiscraper.rag.eval.metrics import precision_at_k


def test_precision_at_k_basico():
    ranking = [101, 102, 103, 104, 105]
    relevantes = {101, 103}
    assert precision_at_k(ranking, relevantes, k=5) == pytest.approx(2 / 5)


def test_precision_at_k_todos_relevantes():
    ranking = [101, 102, 103]
    relevantes = {101, 102, 103}
    assert precision_at_k(ranking, relevantes, k=3) == 1.0


def test_precision_at_k_ninguno_relevante():
    ranking = [101, 102, 103]
    relevantes = {999}
    assert precision_at_k(ranking, relevantes, k=3) == 0.0


def test_precision_at_k_k_mayor_que_ranking():
    ranking = [101, 102]
    relevantes = {101}
    # k=5 pero el ranking tiene 2 elementos -> divide por k=5
    assert precision_at_k(ranking, relevantes, k=5) == pytest.approx(1 / 5)


def test_precision_at_k_relevantes_vacio_retorna_nan():
    import math
    assert math.isnan(precision_at_k([101], set(), k=1))


def test_precision_at_k_k_invalido():
    with pytest.raises(ValueError):
        precision_at_k([101], {101}, k=0)
```

- [ ] **Step 7.2: Correr — fallan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

Expected: 5 passed, 6 nuevos fallan por import.

- [ ] **Step 7.3: Implementar `precision_at_k`**

Agregar al final de `femiscraper/rag/eval/metrics.py`:

```python
def precision_at_k(
    ranking: Sequence[int],
    relevantes: Iterable[int],
    k: int,
) -> float:
    """Precision en los top-k del ranking.

    P@k = |relevantes en top-k| / k

    Retorna nan si relevantes esta vacio.
    Levanta ValueError si k <= 0.
    """
    if k <= 0:
        raise ValueError(f"k debe ser > 0; recibido {k}")
    relevantes_set = set(relevantes)
    if not relevantes_set:
        return math.nan
    top_k = ranking[:k]
    hits = sum(1 for id_ in top_k if id_ in relevantes_set)
    return hits / k
```

- [ ] **Step 7.4: Correr — todos pasan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

Expected: 11 passed.

- [ ] **Step 7.5: Commit**

```bash
git add femiscraper/rag/eval/metrics.py tests/rag/eval/test_metrics.py
git commit -m "feat(f5): precision_at_k en eval/metrics"
```

---

## Tarea 8 — Métricas IR: `recall_at_k`

**Files:**
- Modify: `femiscraper/rag/eval/metrics.py`
- Modify: `tests/rag/eval/test_metrics.py`

- [ ] **Step 8.1: Tests**

Agregar al final de `tests/rag/eval/test_metrics.py`:

```python
from femiscraper.rag.eval.metrics import recall_at_k


def test_recall_at_k_basico():
    ranking = [101, 102, 103]
    relevantes = {101, 102, 999}  # 999 no esta en ranking
    # recall@3 = 2 / 3
    assert recall_at_k(ranking, relevantes, k=3) == pytest.approx(2 / 3)


def test_recall_at_k_todos_recuperados():
    ranking = [101, 102, 103]
    relevantes = {101, 102}
    assert recall_at_k(ranking, relevantes, k=3) == 1.0


def test_recall_at_k_ninguno_recuperado():
    ranking = [201, 202]
    relevantes = {101, 102}
    assert recall_at_k(ranking, relevantes, k=2) == 0.0


def test_recall_at_k_relevantes_vacio_retorna_nan():
    import math
    assert math.isnan(recall_at_k([101], set(), k=1))


def test_recall_at_k_k_invalido():
    with pytest.raises(ValueError):
        recall_at_k([101], {101}, k=0)
```

- [ ] **Step 8.2: Correr — fallan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

Expected: tests nuevos fallan por import.

- [ ] **Step 8.3: Implementar `recall_at_k`**

Agregar al final de `femiscraper/rag/eval/metrics.py`:

```python
def recall_at_k(
    ranking: Sequence[int],
    relevantes: Iterable[int],
    k: int,
) -> float:
    """Recall en los top-k del ranking.

    R@k = |relevantes en top-k| / |relevantes|

    Retorna nan si relevantes esta vacio.
    Levanta ValueError si k <= 0.
    """
    if k <= 0:
        raise ValueError(f"k debe ser > 0; recibido {k}")
    relevantes_set = set(relevantes)
    if not relevantes_set:
        return math.nan
    top_k = ranking[:k]
    hits = sum(1 for id_ in top_k if id_ in relevantes_set)
    return hits / len(relevantes_set)
```

- [ ] **Step 8.4: Correr — todos pasan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

Expected: 16 passed.

- [ ] **Step 8.5: Commit**

```bash
git add femiscraper/rag/eval/metrics.py tests/rag/eval/test_metrics.py
git commit -m "feat(f5): recall_at_k en eval/metrics"
```

---

## Tarea 9 — Métricas IR: `ndcg_at_k`

**Files:**
- Modify: `femiscraper/rag/eval/metrics.py`
- Modify: `tests/rag/eval/test_metrics.py`

- [ ] **Step 9.1: Tests**

Agregar al final de `tests/rag/eval/test_metrics.py`:

```python
from femiscraper.rag.eval.metrics import ndcg_at_k


def test_ndcg_at_k_ranking_perfecto_es_1():
    # Relevantes en posiciones 1, 2 -> DCG e IDCG iguales -> 1
    ranking = [101, 102, 999]
    relevantes = {101, 102}
    assert ndcg_at_k(ranking, relevantes, k=3) == pytest.approx(1.0)


def test_ndcg_at_k_ningun_relevante_es_0():
    ranking = [201, 202, 203]
    relevantes = {101, 102}
    assert ndcg_at_k(ranking, relevantes, k=3) == 0.0


def test_ndcg_at_k_relevante_en_posicion_2():
    # ranking=[no, si, no], relevantes={102}
    # DCG  = 1/log2(2+1) = 1/log2(3)
    # IDCG = 1/log2(1+1) = 1/log2(2) = 1
    # nDCG = 1/log2(3)
    import math
    ranking = [101, 102, 103]
    relevantes = {102}
    expected = (1 / math.log2(3))
    assert ndcg_at_k(ranking, relevantes, k=3) == pytest.approx(expected)


def test_ndcg_at_k_relevantes_vacio_retorna_nan():
    import math
    assert math.isnan(ndcg_at_k([101], set(), k=1))


def test_ndcg_at_k_k_invalido():
    with pytest.raises(ValueError):
        ndcg_at_k([101], {101}, k=0)
```

- [ ] **Step 9.2: Correr — fallan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

- [ ] **Step 9.3: Implementar `ndcg_at_k`**

Agregar al final de `femiscraper/rag/eval/metrics.py`:

```python
def ndcg_at_k(
    ranking: Sequence[int],
    relevantes: Iterable[int],
    k: int,
) -> float:
    """nDCG en los top-k del ranking con relevancia binaria.

    DCG@k  = sum_{i=1..k} rel_i / log2(i + 1)   con rel_i in {0, 1}
    IDCG@k = DCG@k del ranking ideal (todos los relevantes primero)
    nDCG@k = DCG@k / IDCG@k

    Retorna nan si relevantes esta vacio.
    Levanta ValueError si k <= 0.
    """
    if k <= 0:
        raise ValueError(f"k debe ser > 0; recibido {k}")
    relevantes_set = set(relevantes)
    if not relevantes_set:
        return math.nan

    top_k = ranking[:k]
    dcg = sum(
        1.0 / math.log2(i + 1)
        for i, id_ in enumerate(top_k, start=1)
        if id_ in relevantes_set
    )

    # IDCG = ranking ideal: min(|relevantes|, k) relevantes en posiciones 1..n
    n_ideal = min(len(relevantes_set), k)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, n_ideal + 1))

    if idcg == 0:
        return 0.0
    return dcg / idcg
```

- [ ] **Step 9.4: Correr — pasan**

```bash
uv run pytest tests/rag/eval/test_metrics.py -v
```

Expected: 21 passed.

- [ ] **Step 9.5: Lint**

```bash
uv run ruff check femiscraper/rag/eval/metrics.py tests/rag/eval/test_metrics.py
```

- [ ] **Step 9.6: Commit**

```bash
git add femiscraper/rag/eval/metrics.py tests/rag/eval/test_metrics.py
git commit -m "feat(f5): ndcg_at_k en eval/metrics"
```

---

## Tarea 10 — Baseline BM25

**Files:**
- Create: `femiscraper/rag/eval/bm25.py`
- Create: `tests/rag/eval/test_bm25.py`

- [ ] **Step 10.1: Tests**

Crear `tests/rag/eval/test_bm25.py`:

```python
import pytest

from femiscraper.rag.eval.bm25 import BM25Index


@pytest.fixture
def corpus_simple():
    return [
        (1, "Femicidio en La Quiaca: investigan a la pareja"),
        (2, "Choque en cadena en Ruta 9"),
        (3, "Detenido por violencia de genero en Palpala"),
        (4, "Tentativa de femicidio en Perico"),
        (5, "Robo en supermercado de San Salvador"),
    ]


def test_bm25_index_construye_sin_error(corpus_simple):
    idx = BM25Index(corpus_simple)
    assert idx.size == 5


def test_bm25_query_devuelve_top_k(corpus_simple):
    idx = BM25Index(corpus_simple)
    results = idx.query("femicidio", top_k=3)
    ids = [id_ for id_, _ in results]
    # los documentos con la palabra "femicidio" (1 y 4) deben estar en el top
    assert 1 in ids
    assert 4 in ids
    assert len(results) <= 3


def test_bm25_query_es_determinista(corpus_simple):
    idx = BM25Index(corpus_simple)
    r1 = idx.query("femicidio", top_k=5)
    r2 = idx.query("femicidio", top_k=5)
    assert r1 == r2


def test_bm25_query_vacio_levanta_error(corpus_simple):
    idx = BM25Index(corpus_simple)
    with pytest.raises(ValueError):
        idx.query("", top_k=3)


def test_bm25_query_sin_matches_retorna_scores_bajos(corpus_simple):
    idx = BM25Index(corpus_simple)
    results = idx.query("astronauta marte", top_k=5)
    # No deben retornar errors; los scores serán 0 o muy bajos
    assert len(results) <= 5
    assert all(score >= 0 for _, score in results)
```

- [ ] **Step 10.2: Correr — fallan**

```bash
uv run pytest tests/rag/eval/test_bm25.py -v
```

- [ ] **Step 10.3: Implementar `BM25Index`**

Crear `femiscraper/rag/eval/bm25.py`:

```python
import re
from collections.abc import Sequence

from rank_bm25 import BM25Okapi

_TOKEN_RE = re.compile(r"\b\w+\b", re.UNICODE)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text)]


class BM25Index:
    """Baseline lexical para comparar con retrieval semantico."""

    def __init__(self, corpus: Sequence[tuple[int, str]]) -> None:
        self._ids: list[int] = [id_ for id_, _ in corpus]
        self._tokens: list[list[str]] = [_tokenize(text) for _, text in corpus]
        self._bm25 = BM25Okapi(self._tokens)

    @property
    def size(self) -> int:
        return len(self._ids)

    def query(self, text: str, top_k: int) -> list[tuple[int, float]]:
        if not text or not text.strip():
            raise ValueError("query no puede estar vacio")
        if top_k <= 0:
            raise ValueError(f"top_k debe ser > 0; recibido {top_k}")
        tokens = _tokenize(text)
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(
            zip(self._ids, scores, strict=True),
            key=lambda pair: pair[1],
            reverse=True,
        )
        return [(id_, float(score)) for id_, score in ranked[:top_k]]
```

- [ ] **Step 10.4: Correr — pasan**

```bash
uv run pytest tests/rag/eval/test_bm25.py -v
```

Expected: 5 passed.

- [ ] **Step 10.5: Lint**

```bash
uv run ruff check femiscraper/rag/eval/bm25.py tests/rag/eval/test_bm25.py
```

- [ ] **Step 10.6: Commit**

```bash
git add femiscraper/rag/eval/bm25.py tests/rag/eval/test_bm25.py
git commit -m "feat(f5): BM25Index baseline lexical para eval comparativo"
```

---

## Tarea 11 — Loader del eval set YAML

**Files:**
- Create: `femiscraper/rag/eval/eval_set.py`
- Create: `tests/rag/eval/test_eval_set.py`
- Create (en el test): fixture YAML inline

- [ ] **Step 11.1: Tests**

Crear `tests/rag/eval/test_eval_set.py`:

```python
import textwrap

import pytest

from femiscraper.rag.eval.eval_set import QueryAnnotation, load_eval_set


def test_load_eval_set_basico(tmp_path):
    yaml_content = textwrap.dedent(
        """
        - id: q01
          tipo: geografica
          query: "femicidios en La Quiaca"
          relevant_ids: [142, 287]
          notas: "Caso de prueba"

        - id: q02
          tipo: temporal
          query: "femicidios en 2025"
          relevant_ids: [142]
        """
    )
    path = tmp_path / "eval.yaml"
    path.write_text(yaml_content)

    items = load_eval_set(path)

    assert len(items) == 2
    assert items[0] == QueryAnnotation(
        id="q01",
        tipo="geografica",
        query="femicidios en La Quiaca",
        relevant_ids=frozenset({142, 287}),
        notas="Caso de prueba",
    )
    assert items[1].id == "q02"
    assert items[1].notas is None


def test_load_eval_set_archivo_inexistente_falla(tmp_path):
    path = tmp_path / "no_existe.yaml"
    with pytest.raises(FileNotFoundError):
        load_eval_set(path)


def test_load_eval_set_ids_duplicados_levanta_error(tmp_path):
    yaml_content = textwrap.dedent(
        """
        - id: q01
          tipo: geografica
          query: "x"
          relevant_ids: [1]
        - id: q01
          tipo: temporal
          query: "y"
          relevant_ids: [2]
        """
    )
    path = tmp_path / "eval.yaml"
    path.write_text(yaml_content)

    with pytest.raises(ValueError, match="duplicad"):
        load_eval_set(path)


def test_load_eval_set_campos_faltantes_levanta_error(tmp_path):
    yaml_content = textwrap.dedent(
        """
        - id: q01
          tipo: geografica
          query: "x"
        """
    )
    # falta relevant_ids
    path = tmp_path / "eval.yaml"
    path.write_text(yaml_content)

    with pytest.raises((KeyError, TypeError, ValueError)):
        load_eval_set(path)
```

- [ ] **Step 11.2: Correr — fallan**

```bash
uv run pytest tests/rag/eval/test_eval_set.py -v
```

- [ ] **Step 11.3: Implementar el loader**

Crear `femiscraper/rag/eval/eval_set.py`:

```python
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class QueryAnnotation:
    id: str
    tipo: str
    query: str
    relevant_ids: frozenset[int]
    notas: str | None = None


def load_eval_set(path: Path) -> list[QueryAnnotation]:
    """Carga el eval set desde un YAML.

    Estructura esperada:
        - id: q01
          tipo: geografica
          query: "femicidios en La Quiaca"
          relevant_ids: [142, 287]
          notas: "opcional"

    Valida que no haya ids duplicados.
    """
    if not path.exists():
        raise FileNotFoundError(f"Eval set no encontrado: {path}")
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or []
    if not isinstance(raw, list):
        raise ValueError(f"Eval set debe ser una lista; recibido {type(raw).__name__}")

    items: list[QueryAnnotation] = []
    ids_vistos: set[str] = set()
    for i, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"Entrada {i}: debe ser dict, recibido {type(entry).__name__}")
        missing = {"id", "tipo", "query", "relevant_ids"} - set(entry.keys())
        if missing:
            raise KeyError(f"Entrada {i}: faltan campos {sorted(missing)}")
        if entry["id"] in ids_vistos:
            raise ValueError(f"id duplicado: {entry['id']}")
        ids_vistos.add(entry["id"])
        items.append(
            QueryAnnotation(
                id=entry["id"],
                tipo=entry["tipo"],
                query=entry["query"],
                relevant_ids=frozenset(int(x) for x in entry["relevant_ids"]),
                notas=entry.get("notas"),
            )
        )
    return items
```

- [ ] **Step 11.4: Correr — pasan**

```bash
uv run pytest tests/rag/eval/test_eval_set.py -v
```

Expected: 4 passed.

- [ ] **Step 11.5: Commit**

```bash
git add femiscraper/rag/eval/eval_set.py tests/rag/eval/test_eval_set.py
git commit -m "feat(f5): loader del eval set YAML con validacion de duplicados"
```

---

## Tarea 12 — Test de integración del Retriever con DB real

**Files:**
- Create: `tests/rag/test_integration.py`

- [ ] **Step 12.1: Test marcado `slow` + `integration`**

Crear `tests/rag/test_integration.py`:

```python
"""Tests end-to-end del Retriever contra Postgres real con pgvector.

Requiere docker compose up -d postgres + alembic upgrade head.
Carga el modelo e5-base desde cache local /tmp/multilingual-e5-base
(se usa el mismo path que la pipeline de F4 dejo en la DB).
"""
from datetime import date

import pytest

from femiscraper.embeddings.local import LocalEmbedder
from femiscraper.rag.filters import RAGFilters
from femiscraper.rag.retriever import Retriever
from femiscraper.storage.db import SessionLocal
from femiscraper.storage.repository import NoticiaRepository

pytestmark = [pytest.mark.slow, pytest.mark.integration]


@pytest.fixture(scope="module")
def real_retriever():
    embedder = LocalEmbedder(
        "/tmp/multilingual-e5-base",
        dim=768,
        passage_prefix="passage: ",
        query_prefix="query: ",
        device="cpu",
    )
    session = SessionLocal()
    repo = NoticiaRepository(session)
    return Retriever(embedder, repo, top_k=5)


def test_retrieve_end_to_end_query_real(real_retriever):
    result = real_retriever.retrieve("femicidio en Jujuy")
    assert len(result.docs) > 0
    assert all(d.distancia >= 0 for d in result.docs)
    assert result.duracion_ms > 0


def test_retrieve_filtra_por_fuente_real(real_retriever):
    result = real_retriever.retrieve(
        "violencia de genero", filtros=RAGFilters(fuente=["todojujuy"])
    )
    fuentes = {d.noticia.fuente for d in result.docs}
    assert fuentes <= {"todojujuy"}


def test_retrieve_filtra_por_rango_fechas_real(real_retriever):
    result = real_retriever.retrieve(
        "femicidio",
        filtros=RAGFilters(
            fecha_desde=date(2025, 1, 1), fecha_hasta=date(2025, 12, 31)
        ),
    )
    fechas = [d.noticia.fecha for d in result.docs]
    assert all(date(2025, 1, 1) <= f <= date(2025, 12, 31) for f in fechas)
```

- [ ] **Step 12.2: Verificar que docker postgres esta arriba y el modelo en cache**

```bash
docker compose ps
ls /tmp/multilingual-e5-base
```

Expected: `postgres` healthy + lista de archivos del modelo.

- [ ] **Step 12.3: Correr el test slow + integration**

```bash
uv run pytest tests/rag/test_integration.py -v -m "slow"
```

Expected: 3 passed (puede tomar 30-60s por la carga del modelo).

- [ ] **Step 12.4: Confirmar que la suite normal NO corre estos tests**

```bash
uv run pytest tests/rag/ -v -m "not slow"
```

Expected: solo corren los tests rápidos (filters, retriever con mocks, metrics, bm25, eval_set), no los de integración.

- [ ] **Step 12.5: Commit**

```bash
git add tests/rag/test_integration.py
git commit -m "test(f5): integracion end-to-end del Retriever contra DB real"
```

---

## Tarea 13 — Smoke test manual del CLI con DB real

**Files:** ninguno nuevo

- [ ] **Step 13.1: Buscar con output text**

```bash
uv run python -m femiscraper.main search "femicidio en La Quiaca" --top-k 5 --output text
```

Expected: imprime 5 noticias con `[rank] (distancia) fuente fecha | titulo`. Algunas deben tener "Quiaca" en el título.

- [ ] **Step 13.2: Buscar con output json y filtros**

```bash
uv run python -m femiscraper.main search "violencia de genero" --fuente todojujuy --fecha-desde 2025-01-01 --top-k 3 --output json | head -50
```

Expected: JSON válido con `docs[*].fuente == "todojujuy"` y `fecha >= 2025-01-01`.

- [ ] **Step 13.3: Query vacío sale != 0**

```bash
uv run python -m femiscraper.main search "" && echo "BUG" || echo "OK"
```

Expected: imprime "OK".

- [ ] **Step 13.4: Smoke test con clasificación inválida**

```bash
uv run python -m femiscraper.main search "x" --clasificacion foo && echo "BUG" || echo "OK"
```

Expected: imprime "OK".

(No hay commit — sólo verificación manual.)

---

## Tarea 14 — Borrador del eval set (20 queries)

**Files:**
- Create: `data/rag_eval_set.yaml`

- [ ] **Step 14.1: Crear el archivo con 20 queries propuestas**

Crear `data/rag_eval_set.yaml`:

```yaml
# Eval set para retrieval — F5
#
# Borrador propuesto por el alumno; relevant_ids quedan en blanco hasta la
# sesion de anotacion con la co-directora.
#
# Tipos: geografica, temporal, vinculo, modalidad, interseccional,
#        estado_judicial, open_ended

- id: q01
  tipo: geografica
  query: "femicidios en La Quiaca"
  relevant_ids: []
  notas: "Lugar mencionado en el contenido"

- id: q02
  tipo: geografica
  query: "violencia de genero en Palpala"
  relevant_ids: []
  notas: "Otro municipio importante de Jujuy"

- id: q03
  tipo: geografica
  query: "femicidios en localidades fronterizas"
  relevant_ids: []
  notas: "Concepto general — La Quiaca, Villazon"

- id: q04
  tipo: temporal
  query: "femicidios durante 2025"
  relevant_ids: []
  notas: "Filtro temporal implicito"

- id: q05
  tipo: temporal
  query: "casos en el verano de 2026"
  relevant_ids: []
  notas: "Rango de fechas implicito"

- id: q06
  tipo: vinculo
  query: "femicidios cometidos por la pareja"
  relevant_ids: []
  notas: "Relacion victima-agresor"

- id: q07
  tipo: vinculo
  query: "agresores ex-pareja con denuncias previas"
  relevant_ids: []
  notas: "Vinculo + antecedente"

- id: q08
  tipo: modalidad
  query: "femicidios con arma blanca"
  relevant_ids: []
  notas: "Modalidad — cuchillo, navaja"

- id: q09
  tipo: modalidad
  query: "victimas quemadas o calcinadas"
  relevant_ids: []
  notas: "Modalidad — fuego"

- id: q10
  tipo: modalidad
  query: "estrangulamiento o asfixia"
  relevant_ids: []

- id: q11
  tipo: interseccional
  query: "femicidios de mujeres indigenas"
  relevant_ids: []
  notas: "Interseccion: genero + pueblo originario"

- id: q12
  tipo: interseccional
  query: "victimas menores de edad"
  relevant_ids: []
  notas: "Genero + edad"

- id: q13
  tipo: interseccional
  query: "violencia hacia mujeres trans en Jujuy"
  relevant_ids: []
  notas: "Genero + identidad"

- id: q14
  tipo: estado_judicial
  query: "femicidios con condena firme"
  relevant_ids: []
  notas: "Trayectoria del caso — sentencia"

- id: q15
  tipo: estado_judicial
  query: "agresor detenido y procesado"
  relevant_ids: []

- id: q16
  tipo: estado_judicial
  query: "casos archivados o sin avance"
  relevant_ids: []
  notas: "Justicia que no llega"

- id: q17
  tipo: open_ended
  query: "violencia institucional contra mujeres"
  relevant_ids: []
  notas: "Query amplia"

- id: q18
  tipo: open_ended
  query: "intento de femicidio donde la victima sobrevive"
  relevant_ids: []
  notas: "Tentativa — concepto"

- id: q19
  tipo: open_ended
  query: "mujeres rescatadas de situaciones de violencia"
  relevant_ids: []
  notas: "Foco en la respuesta, no en el crimen"

- id: q20
  tipo: open_ended
  query: "femicidios y movilizaciones sociales en Jujuy"
  relevant_ids: []
  notas: "Cobertura mediatica del activismo"
```

- [ ] **Step 14.2: Validar que el loader lo lee bien**

```bash
uv run python -c "
from pathlib import Path
from femiscraper.rag.eval.eval_set import load_eval_set
items = load_eval_set(Path('data/rag_eval_set.yaml'))
print(f'Cargadas {len(items)} queries')
for i in items[:3]:
    print(f'  {i.id}: {i.tipo} | {i.query!r}')
"
```

Expected: imprime "Cargadas 20 queries" y muestra las primeras 3.

- [ ] **Step 14.3: Commit**

```bash
git add data/rag_eval_set.yaml
git commit -m "feat(f5): borrador del eval set con 20 queries por 7 tipos tematicos"
```

---

## Tarea 15 — Scaffold del notebook de evaluación

**Files:**
- Create: `notebooks/evaluacion_retrieval.ipynb`

- [ ] **Step 15.1: Crear el notebook con las celdas estructurales**

Crear `notebooks/evaluacion_retrieval.ipynb` (formato JSON). Usar el siguiente contenido — copiarlo tal cual:

```json
{
 "cells": [
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "# Evaluación comparativa de retrieval — F5 + chunks D–G de F4\n",
    "\n",
    "Notebook que corre la matriz **5 embedders × 20 queries + BM25** sobre el corpus\n",
    "snapshot. Outputs:\n",
    "\n",
    "- Tabla comparativa de embedders (decide modelo definitivo de F4)\n",
    "- Métricas sistema-vs-BM25 (entregable de F5)\n",
    "\n",
    "**Pre-requisitos:**\n",
    "- `docker compose up -d postgres` + `uv run alembic upgrade head`\n",
    "- `data/rag_eval_set.yaml` con `relevant_ids` anotados por la co-directora\n",
    "- `VOYAGE_API_KEY` y `OPENAI_API_KEY` en `.env` (sólo para 2 de los 5 modelos)"
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "from pathlib import Path\n",
    "\n",
    "from femiscraper.rag.eval.eval_set import load_eval_set\n",
    "from femiscraper.storage.db import SessionLocal\n",
    "from femiscraper.storage.repository import NoticiaRepository\n",
    "\n",
    "EVAL_SET = load_eval_set(Path('../data/rag_eval_set.yaml'))\n",
    "CACHE_DIR = Path('cache/eval_embeddings')\n",
    "CACHE_DIR.mkdir(parents=True, exist_ok=True)\n",
    "print(f'eval set: {len(EVAL_SET)} queries; tipos: {sorted({q.tipo for q in EVAL_SET})}')\n",
    "\n",
    "session = SessionLocal()\n",
    "repo = NoticiaRepository(session)"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 1. Cargar el corpus snapshot\n",
    "\n",
    "Lee las 1558 noticias y arma una lista `(id, contenido)` reutilizable.\n"
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "from femiscraper.storage.models import Noticia\n",
    "from sqlalchemy import select\n",
    "\n",
    "rows = session.execute(select(Noticia.id, Noticia.contenido).order_by(Noticia.id)).all()\n",
    "CORPUS = [(int(r.id), r.contenido) for r in rows]\n",
    "print(f'corpus: {len(CORPUS)} noticias')"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 2. Factories de embedders\n",
    "\n",
    "Mismos modelos que `_EMBEDDER_FACTORIES` en `femiscraper/main.py`. Reusados aca para evitar drift."
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "from femiscraper.embeddings.local import LocalEmbedder\n",
    "from femiscraper.embeddings.openai import OpenAIEmbedder\n",
    "from femiscraper.embeddings.voyage import VoyageEmbedder\n",
    "\n",
    "EMBEDDER_FACTORIES = {\n",
    "    'mpnet-multilingual': lambda: LocalEmbedder(\n",
    "        'sentence-transformers/paraphrase-multilingual-mpnet-base-v2', dim=768, device='cpu'\n",
    "    ),\n",
    "    'hiiamsid-es': lambda: LocalEmbedder(\n",
    "        'hiiamsid/sentence_similarity_spanish_es', dim=768, device='cpu'\n",
    "    ),\n",
    "    'e5-base': lambda: LocalEmbedder(\n",
    "        '/tmp/multilingual-e5-base', dim=768,\n",
    "        passage_prefix='passage: ', query_prefix='query: ', device='cpu'\n",
    "    ),\n",
    "    'voyage-3': lambda: VoyageEmbedder('voyage-3'),\n",
    "    'openai-3-small': lambda: OpenAIEmbedder('text-embedding-3-small', dim=1536),\n",
    "}\n",
    "list(EMBEDDER_FACTORIES.keys())"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 3. Cache de embeddings del corpus\n",
    "\n",
    "Para cada embedder, embeber las 1558 noticias y guardar en `.npy`. Primera corrida es lenta (modelos locales) o cuesta (APIs). Sucesivas leen del cache."
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "import numpy as np\n",
    "\n",
    "def get_or_compute_corpus_embeddings(model_key: str):\n",
    "    path = CACHE_DIR / f'{model_key}.npy'\n",
    "    if path.exists():\n",
    "        return np.load(path)\n",
    "    embedder = EMBEDDER_FACTORIES[model_key]()\n",
    "    texts = [c for _, c in CORPUS]\n",
    "    vecs = np.array(embedder.embed_documents(texts), dtype=np.float32)\n",
    "    np.save(path, vecs)\n",
    "    return vecs\n",
    "\n",
    "# Descomentar para correr todos los embedders (puede tomar 5-30 min total)\n",
    "# for key in EMBEDDER_FACTORIES:\n",
    "#     vecs = get_or_compute_corpus_embeddings(key)\n",
    "#     print(f'{key}: shape={vecs.shape}')"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 4. Retrieval por embedder × query (in-memory, sin tocar DB)\n",
    "\n",
    "Calcula coseno entre cada query y todos los docs cacheados; toma top-10."
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "def cosine_topk(query_vec, corpus_vecs, top_k=10):\n",
    "    qn = query_vec / (np.linalg.norm(query_vec) + 1e-12)\n",
    "    cn = corpus_vecs / (np.linalg.norm(corpus_vecs, axis=1, keepdims=True) + 1e-12)\n",
    "    sims = cn @ qn\n",
    "    dists = 1.0 - sims\n",
    "    idx = np.argsort(dists)[:top_k]\n",
    "    return [(CORPUS[i][0], float(dists[i])) for i in idx]\n",
    "\n",
    "\n",
    "def run_retrieval_matrix(top_k=10):\n",
    "    results = {}\n",
    "    for key in EMBEDDER_FACTORIES:\n",
    "        corpus_vecs = get_or_compute_corpus_embeddings(key)\n",
    "        embedder = EMBEDDER_FACTORIES[key]()\n",
    "        per_query = {}\n",
    "        for ann in EVAL_SET:\n",
    "            qv = np.array(embedder.embed_query(ann.query), dtype=np.float32)\n",
    "            per_query[ann.id] = cosine_topk(qv, corpus_vecs, top_k=top_k)\n",
    "        results[key] = per_query\n",
    "    return results\n",
    "\n",
    "# RESULTS = run_retrieval_matrix(top_k=10)"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 5. Baseline BM25"
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "from femiscraper.rag.eval.bm25 import BM25Index\n",
    "\n",
    "BM25 = BM25Index(CORPUS)\n",
    "\n",
    "def run_bm25(top_k=10):\n",
    "    return {ann.id: BM25.query(ann.query, top_k=top_k) for ann in EVAL_SET}\n",
    "\n",
    "# BM25_RESULTS = run_bm25(top_k=10)"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 6. Tabla de métricas — embedders\n",
    "\n",
    "Promedia MRR, P@5, Recall@5, nDCG@5 sobre las 20 queries. Output: DataFrame que se exporta a `docs/eval_embedders.md`."
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "import math\n",
    "\n",
    "import pandas as pd\n",
    "\n",
    "from femiscraper.rag.eval.metrics import (\n",
    "    mrr, ndcg_at_k, precision_at_k, recall_at_k,\n",
    ")\n",
    "\n",
    "\n",
    "def aggregate_metrics(retrieval_results, k=5):\n",
    "    rows = []\n",
    "    for system, per_q in retrieval_results.items():\n",
    "        metric_values = {'mrr': [], 'p_at_k': [], 'r_at_k': [], 'ndcg_at_k': []}\n",
    "        for ann in EVAL_SET:\n",
    "            ranking = [id_ for id_, _ in per_q[ann.id]]\n",
    "            rel = set(ann.relevant_ids)\n",
    "            metric_values['mrr'].append(mrr(ranking, rel))\n",
    "            metric_values['p_at_k'].append(precision_at_k(ranking, rel, k=k))\n",
    "            metric_values['r_at_k'].append(recall_at_k(ranking, rel, k=k))\n",
    "            metric_values['ndcg_at_k'].append(ndcg_at_k(ranking, rel, k=k))\n",
    "        def _mean(xs):\n",
    "            xs = [x for x in xs if not (isinstance(x, float) and math.isnan(x))]\n",
    "            return sum(xs) / len(xs) if xs else math.nan\n",
    "        rows.append({\n",
    "            'system': system,\n",
    "            'MRR': _mean(metric_values['mrr']),\n",
    "            f'P@{k}': _mean(metric_values['p_at_k']),\n",
    "            f'Recall@{k}': _mean(metric_values['r_at_k']),\n",
    "            f'nDCG@{k}': _mean(metric_values['ndcg_at_k']),\n",
    "        })\n",
    "    return pd.DataFrame(rows)\n",
    "\n",
    "# DF_EMBEDDERS = aggregate_metrics(RESULTS, k=5)\n",
    "# DF_EMBEDDERS"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 7. Tabla sistema vs BM25 (entregable F5)\n",
    "\n",
    "Toma el embedder ganador y lo compara con BM25 sobre las mismas 20 queries."
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "# WINNER = 'e5-base'  # actualizar segun resultado de seccion 6\n",
    "# DF_F5 = aggregate_metrics({WINNER: RESULTS[WINNER], 'BM25': BM25_RESULTS}, k=5)\n",
    "# DF_F5"
   ]
  },
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "## 8. Análisis cualitativo por tipo de query\n",
    "\n",
    "Para cada tipo (geografica, temporal, etc.), mostrar 1-2 queries donde el sistema gana y donde pierde frente a BM25. Insumo principal del `docs/eval_retrieval.md`."
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "# def por_tipo_df(retrieval_results, winner, k=5):\n",
    "#     rows = []\n",
    "#     for ann in EVAL_SET:\n",
    "#         rel = set(ann.relevant_ids)\n",
    "#         r_winner = [id_ for id_, _ in retrieval_results[winner][ann.id]]\n",
    "#         r_bm25 = [id_ for id_, _ in BM25_RESULTS[ann.id]]\n",
    "#         rows.append({\n",
    "#             'id': ann.id, 'tipo': ann.tipo, 'query': ann.query,\n",
    "#             f'{winner}_MRR': mrr(r_winner, rel),\n",
    "#             'BM25_MRR': mrr(r_bm25, rel),\n",
    "#         })\n",
    "#     return pd.DataFrame(rows).sort_values('tipo')\n",
    "# por_tipo_df(RESULTS, WINNER)"
   ]
  }
 ],
 "metadata": {
  "kernelspec": {
   "display_name": "Python 3",
   "language": "python",
   "name": "python3"
  },
  "language_info": {"name": "python", "version": "3.13"}
 },
 "nbformat": 4,
 "nbformat_minor": 5
}
```

- [ ] **Step 15.2: Verificar que el notebook abre sin error**

```bash
uv run --extra eval jupyter nbconvert --to notebook --execute notebooks/evaluacion_retrieval.ipynb --output /tmp/_test_nb.ipynb 2>&1 | head -20
```

Expected: las primeras 3 celdas (markdown + setup + corpus) corren sin error. Las celdas que dependen de `RESULTS`/`BM25_RESULTS` están comentadas — no ejecutan nada que rompa.

- [ ] **Step 15.3: Commit**

```bash
git add notebooks/evaluacion_retrieval.ipynb
git commit -m "feat(f5): scaffold del notebook de evaluacion comparativa"
```

---

## Tarea 16 — Verificación final de la suite

**Files:** ninguno nuevo

- [ ] **Step 16.1: Correr toda la suite de tests rápidos**

```bash
uv run pytest -v -m "not slow"
```

Expected: todos los tests pasan, incluyendo storage, embeddings, scrapers, dataset, rag, CLI.

- [ ] **Step 16.2: Lint completo**

```bash
uv run ruff check femiscraper/rag/ tests/rag/ femiscraper/main.py tests/test_cli_search.py
```

Expected: sin errores.

- [ ] **Step 16.3: Verificar que alembic está sincronizado**

```bash
uv run alembic check
```

Expected: `No new upgrade operations detected.`

- [ ] **Step 16.4: Smoke test integrado**

```bash
uv run python -m femiscraper.main search "femicidios en La Quiaca durante 2025" \
    --fecha-desde 2025-01-01 --fecha-hasta 2025-12-31 \
    --top-k 5 --output text
```

Expected: 5 resultados de 2025 con títulos coherentes.

---

## Milestone 17 — Sesión con la co-directora (manual — bloquea h–j)

**No es una tarea de código.** Bloquea la ejecución del notebook completo.

- [ ] **Step 17.1: Compartir el borrador de queries**

Enviar a la co-directora el archivo `data/rag_eval_set.yaml` con las 20 queries propuestas.

- [ ] **Step 17.2: Para cada query, sugerir candidatos con BM25**

```bash
uv run python -c "
from pathlib import Path
from sqlalchemy import select
from femiscraper.rag.eval.bm25 import BM25Index
from femiscraper.rag.eval.eval_set import load_eval_set
from femiscraper.storage.db import SessionLocal
from femiscraper.storage.models import Noticia

with SessionLocal() as s:
    rows = s.execute(select(Noticia.id, Noticia.titulo, Noticia.contenido).order_by(Noticia.id)).all()

corpus = [(int(r.id), r.contenido) for r in rows]
titulos = {int(r.id): r.titulo for r in rows}
bm25 = BM25Index(corpus)

for ann in load_eval_set(Path('data/rag_eval_set.yaml')):
    print(f'### {ann.id} ({ann.tipo}): {ann.query}')
    for id_, score in bm25.query(ann.query, top_k=15):
        print(f'  [{id_}] ({score:.2f}) {titulos[id_][:80]}')
    print()
" > docs/eval_candidatos_bm25.md
```

Esto genera un documento de candidatos por query — la co-directora marca cuáles son verdaderamente relevantes.

- [ ] **Step 17.3: Sesión con co-directora**

Revisar candidatos juntos. Marcar `relevant_ids` para cada query. Esperar ~3-4 h.

- [ ] **Step 17.4: Actualizar `data/rag_eval_set.yaml`**

Llenar `relevant_ids: [...]` para las 20 queries con lo anotado.

- [ ] **Step 17.5: Validar con el loader**

```bash
uv run python -c "
from pathlib import Path
from femiscraper.rag.eval.eval_set import load_eval_set
items = load_eval_set(Path('data/rag_eval_set.yaml'))
sin_relevantes = [q.id for q in items if not q.relevant_ids]
print(f'Queries sin relevant_ids: {sin_relevantes}')
assert not sin_relevantes, 'Faltan anotaciones'
print('OK: todas las queries tienen relevant_ids')
"
```

Expected: imprime "OK: todas las queries tienen relevant_ids".

- [ ] **Step 17.6: Commit del eval set anotado**

```bash
git add data/rag_eval_set.yaml docs/eval_candidatos_bm25.md
git commit -m "feat(f5): eval set anotado con co-directora — 20 queries con relevant_ids"
```

---

## Milestone 18 — Correr el eval completo (post-anotación)

- [ ] **Step 18.1: Abrir el notebook en JupyterLab**

```bash
uv run --extra eval jupyter lab notebooks/evaluacion_retrieval.ipynb
```

- [ ] **Step 18.2: Descomentar las invocaciones**

En las celdas 4, 6, 7, 8 — descomentar las líneas que computan `RESULTS`, `BM25_RESULTS`, `DF_EMBEDDERS`, `DF_F5`, `por_tipo_df`.

- [ ] **Step 18.3: Ejecutar todas las celdas**

`Cell > Run All`. Primera corrida: ~10-30 min (descarga + cache de los 5 embedders). Sucesivas: < 1 min.

- [ ] **Step 18.4: Anotar el modelo ganador**

En la celda 7, actualizar `WINNER = '<nombre del ganador>'`. Re-correr esa celda y las siguientes.

- [ ] **Step 18.5: Commit del cache de notebooks (no, ya está gitignored — sólo confirmar)**

```bash
ls notebooks/cache/eval_embeddings/
git status notebooks/cache/  # debe estar vacío
```

---

## Milestone 19 — Escribir `docs/eval_embedders.md` (cierra F4)

- [ ] **Step 19.1: Generar la tabla en markdown desde el DataFrame**

En el notebook, en una celda nueva al final:

```python
print(DF_EMBEDDERS.to_markdown(index=False, floatfmt=".4f"))
```

Copiar la salida.

- [ ] **Step 19.2: Crear `docs/eval_embedders.md`**

Plantilla (rellenar `...` con los valores reales):

```markdown
# Evaluación comparativa de embedders — F4

**Fecha**: 2026-MM-DD
**Eval set**: 20 queries anotadas con la co-directora (ver `data/rag_eval_set.yaml`)
**Corpus**: 1558 noticias del snapshot 2026-05-22

## Resultados

<tabla del DataFrame DF_EMBEDDERS>

## Modelo seleccionado

**Ganador**: `...`

## Justificación

... (3-5 parrafos: calidad de las metricas, costo, latencia, reproducibilidad, sesgo si aplica) ...

## Plan de accion

- Si gana e5-base: confirmar la eleccion provisoria. Sin cambios al corpus actual.
- Si gana otro: re-embeber con `uv run python -m femiscraper.main embed --model <nuevo>` (requiere actualizar EMBEDDING_DIM si la dim cambia).
```

- [ ] **Step 19.3: Commit**

```bash
git add docs/eval_embedders.md
git commit -m "docs(f4): eval comparativo de 5 embedders — cierra chunks D-G"
```

---

## Milestone 20 — Escribir `docs/eval_retrieval.md` (entregable F5)

- [ ] **Step 20.1: Generar la tabla F5 desde el DataFrame**

En el notebook:

```python
print(DF_F5.to_markdown(index=False, floatfmt=".4f"))
```

Copiar la salida.

- [ ] **Step 20.2: Análisis cualitativo por tipo**

En el notebook:

```python
print(por_tipo_df(RESULTS, WINNER).to_markdown(index=False, floatfmt=".4f"))
```

- [ ] **Step 20.3: Crear `docs/eval_retrieval.md`**

Plantilla:

```markdown
# Evaluación del retrieval semántico — F5

**Sistema**: `<ganador>` (embedder elegido en eval_embedders.md)
**Baseline**: BM25 lexical
**Eval set**: 20 queries × 7 tipos temáticos (ver `data/rag_eval_set.yaml`)

## Resultados agregados

<tabla DF_F5>

## Resultados por tipo de query

<tabla por_tipo_df>

## Análisis cualitativo

### Geográfica
... (1-2 queries con ejemplos donde gana semantico/BM25) ...

### Temporal
...

### Vinculo
...

### Modalidad
...

### Interseccional
...

### Estado judicial
...

### Open-ended
...

## Conclusiones

... (¿el semantico vale la pena vs BM25? ¿en que tipos? ¿queries donde ambos fallan?) ...

## Limitaciones del eval

- N=20 queries: ilustrativo, no inferencia estadistica formal
- Anotacion por una sola co-directora (no medimos inter-rater)
- Corpus snapshot 2026-05-22 — no se actualizan resultados si crece el corpus
```

- [ ] **Step 20.4: Commit**

```bash
git add docs/eval_retrieval.md
git commit -m "docs(f5): eval del retrieval semantico vs BM25 — entregable F5"
```

---

## Milestone 21 — Cierre de F4 y F5 en el vault Obsidian

**Files:**
- Modify: `<vault>/01 - Projects/Fases TF/F4 - Vectorizacion y base semantica.md`
- Modify: `<vault>/01 - Projects/Fases TF/F5 - Implementacion RAG.md`

- [ ] **Step 21.1: Actualizar frontmatter de F4**

```yaml
estado: completada
horas_reales: <total final>
fecha_fin: 2026-MM-DD
```

Marcar chunks C, D, E, F, G como `[x]` con referencia al notebook y al doc.

- [ ] **Step 21.2: Actualizar frontmatter de F5**

```yaml
estado: completada
horas_reales: <total final>
fecha_fin: 2026-MM-DD
```

Documentar el alcance retrieval-only y agregar link al spec.

- [ ] **Step 21.3: Commit en el repo del vault**

(En `<vault>`)

```bash
git add "01 - Projects/Fases TF/F4 - Vectorizacion y base semantica.md" \
        "01 - Projects/Fases TF/F5 - Implementacion RAG.md"
git commit -m "vault: cierre F4 (eval comparativo) y F5 (retrieval + eval)"
```

---

## Milestone 22 — Re-embeber el corpus si gana otro modelo (condicional)

**Solo si el ganador en `docs/eval_embedders.md` ≠ `intfloat/multilingual-e5-base`.**

- [ ] **Step 22.1: Actualizar settings**

En `femiscraper/config.py` o `.env`:

```
EMBEDDING_MODEL=<id del ganador>
EMBEDDING_DIM=<nueva dim>
```

- [ ] **Step 22.2: Si la dim cambia, generar migración Alembic**

```bash
uv run alembic revision -m "ajusta_dim_embedding_a_<N>"
```

Editar la migración para alterar la columna `embedding`:

```python
def upgrade():
    op.alter_column('noticias', 'embedding', type_=Vector(<N>), postgresql_using='NULL')
    op.execute("UPDATE noticias SET embedding_model = NULL, embedding_at = NULL, embedding = NULL")

def downgrade():
    op.alter_column('noticias', 'embedding', type_=Vector(768), postgresql_using='NULL')
```

- [ ] **Step 22.3: Aplicar migración**

```bash
uv run alembic upgrade head
```

- [ ] **Step 22.4: Re-embeber**

```bash
uv run python -m femiscraper.main embed --model <ganador> --include-unclassified
```

- [ ] **Step 22.5: Re-correr smoke test**

```bash
uv run python -m femiscraper.main search "femicidio en La Quiaca" --top-k 5 --output text
```

- [ ] **Step 22.6: Commit**

```bash
git add alembic/versions/ .env.example femiscraper/config.py
git commit -m "chore(f4): cambio de embedder a <ganador> tras eval comparativo"
```

---

## Verificación final

- [ ] Todos los tests pasan: `uv run pytest -v -m "not slow"`
- [ ] Lint sin errores: `uv run ruff check femiscraper/rag/ tests/rag/`
- [ ] CLI smoke: `uv run python -m femiscraper.main search "femicidio" --top-k 3 --output text`
- [ ] `docs/eval_embedders.md` y `docs/eval_retrieval.md` publicados con resultados reales
- [ ] F4 y F5 marcados `completada` en el vault
- [ ] Si cambió el embedder: corpus re-embebido y verificado

## Notas para el implementador

- **Orden recomendado**: tareas 1–16 son código puro y se ejecutan secuencialmente (con commits frecuentes). Milestones 17–22 dependen de la disponibilidad de la co-directora y de resultados del eval — son humano-en-loop.
- **Parallelism**: las tareas 6–9 (métricas individuales) y 10 (BM25) son independientes entre sí y de la tarea 4 (Retriever). En modo subagent-driven se pueden lanzar en paralelo después de la tarea 1.
- **YAGNI**: no agregar features no listadas (re-rank, chunking, auto-detección de filtros, etc.). Si surge la necesidad, queda como follow-up — no modificar el plan en vuelo.
- **TDD**: respetar el ciclo failing test → run → minimal impl → run → commit. Si un test pasa antes de la implementación, está mal escrito.
