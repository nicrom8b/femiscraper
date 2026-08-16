import json
import sys
from datetime import date
from unittest.mock import MagicMock, patch

from femiscraper.rag.filters import RAGFilters
from femiscraper.rag.retriever import RetrievalResult, RetrievedDoc


def _make_noticia(id: int = 1):
    n = MagicMock()
    n.id = id
    n.titulo = f"Título {id}"
    n.fuente = "testfuente"
    n.fecha = date(2025, 3, 15)
    n.url = f"https://example.com/{id}"
    n.contenido = "texto del artículo"
    return n


def _make_retrieval_result(query="femicidio", n_docs=2):
    docs = [
        RetrievedDoc(noticia=_make_noticia(i + 1), distancia=float(i) * 0.1, rank=i + 1)
        for i in range(n_docs)
    ]
    return RetrievalResult(
        docs=docs,
        query=query,
        embedder_model="test-embedder",
        filtros=None,
        duracion_ms=42,
    )


def _run_cli(*argv):
    """Run main() capturing stdout/stderr; returns (exit_code, stdout, stderr)."""
    import io
    from contextlib import redirect_stderr, redirect_stdout

    from femiscraper.main import main

    out = io.StringIO()
    err = io.StringIO()
    code = 0
    with patch.object(sys, "argv", ["femiscraper", *argv]):
        try:
            with redirect_stdout(out), redirect_stderr(err):
                main()
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue(), err.getvalue()


@patch("femiscraper.main._build_retriever")
def test_output_json_valido(mock_build):
    result = _make_retrieval_result()
    mock_retriever = MagicMock()
    mock_retriever.retrieve.return_value = result
    mock_build.return_value = mock_retriever

    code, out, _ = _run_cli("search", "femicidio")

    assert code == 0
    data = json.loads(out)
    assert data["query"] == "femicidio"
    assert "embedder_model" in data
    assert "duracion_ms" in data
    assert "docs" in data
    assert data["docs"][0]["rank"] == 1
    assert "titulo" in data["docs"][0]
    assert "distancia" in data["docs"][0]


@patch("femiscraper.main._build_retriever")
def test_output_text(mock_build):
    result = _make_retrieval_result()
    mock_retriever = MagicMock()
    mock_retriever.retrieve.return_value = result
    mock_build.return_value = mock_retriever

    code, out, _ = _run_cli("search", "femicidio", "--output", "text")

    assert code == 0
    assert "Título" in out


@patch("femiscraper.main._build_retriever")
def test_propaga_filtros(mock_build):
    captured: list[RAGFilters] = []

    def fake_retrieve(query, filtros=None):
        captured.append(filtros)
        return _make_retrieval_result(query=query, n_docs=0)

    mock_retriever = MagicMock()
    mock_retriever.retrieve.side_effect = fake_retrieve
    mock_build.return_value = mock_retriever

    code, _, _ = _run_cli(
        "search", "x",
        "--fuente", "pregon",
        "--clasificacion", "relevante",
        "--fecha-desde", "2025-01-01",
    )

    assert code == 0
    f = captured[0]
    assert list(f.fuente) == ["pregon"]
    assert list(f.clasificacion) == ["relevante"]
    assert f.fecha_desde == date(2025, 1, 1)


def test_query_vacio_codigo_no_cero():
    code, _, _ = _run_cli("search", "")
    assert code != 0


def test_top_k_invalido_codigo_no_cero():
    code, _, _ = _run_cli("search", "x", "--top-k", "0")
    assert code != 0
