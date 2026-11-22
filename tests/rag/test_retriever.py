from datetime import date
from unittest.mock import MagicMock

import pytest

from femiscraper.rag.filters import RAGFilters
from femiscraper.rag.retriever import MAX_TOP_K, Retriever


def _make_mock_noticia(id: int = 1):
    n = MagicMock()
    n.id = id
    n.titulo = f"Título {id}"
    n.fuente = "testfuente"
    n.fecha = date(2025, 1, 1)
    n.url = f"https://example.com/{id}"
    n.contenido = "contenido secreto"
    return n


def _make_embedder(name="e5-base"):
    embedder = MagicMock()
    embedder.name = name
    embedder.embed_query.return_value = [0.0] * 768
    return embedder


def _make_repo(docs=None):
    repo = MagicMock()
    if docs is None:
        docs = [(_make_mock_noticia(i), float(i) * 0.1) for i in range(3)]
    repo.buscar_por_similitud.return_value = docs
    return repo


# ---------------------------------------------------------------------------
# Constructor validation
# ---------------------------------------------------------------------------

def test_top_k_invalido_cero_lanza_error():
    with pytest.raises(ValueError, match=r"\[1.*100\]"):
        Retriever(_make_embedder(), _make_repo(), top_k=0)


def test_top_k_invalido_mayor_max_lanza_error():
    with pytest.raises(ValueError, match=r"\[1.*100\]"):
        Retriever(_make_embedder(), _make_repo(), top_k=MAX_TOP_K + 1)


# ---------------------------------------------------------------------------
# retrieve validation
# ---------------------------------------------------------------------------

def test_query_vacio_lanza_error():
    r = Retriever(_make_embedder(), _make_repo())
    with pytest.raises(ValueError, match="vacio"):
        r.retrieve("")


def test_query_solo_whitespace_lanza_error():
    r = Retriever(_make_embedder(), _make_repo())
    with pytest.raises(ValueError, match="vacio"):
        r.retrieve("   ")


# ---------------------------------------------------------------------------
# retrieve results
# ---------------------------------------------------------------------------

def test_top_k_ordenado_y_rank_1_based():
    n0 = _make_mock_noticia(1)
    n1 = _make_mock_noticia(2)
    n2 = _make_mock_noticia(3)
    repo = _make_repo([(n0, 0.1), (n1, 0.2), (n2, 0.3)])
    r = Retriever(_make_embedder(), repo, top_k=3)

    result = r.retrieve("femicidio")

    assert result.docs[0].rank == 1
    assert result.docs[1].rank == 2
    assert result.docs[2].rank == 3
    assert result.docs[0].distancia <= result.docs[1].distancia


def test_propaga_ragfilters_al_repo():
    repo = _make_repo([])
    r = Retriever(_make_embedder(), repo, top_k=5)
    filtros = RAGFilters(fuente=["todojujuy"], fecha_desde=date(2025, 1, 1))

    r.retrieve("query", filtros=filtros)

    call_kwargs = repo.buscar_por_similitud.call_args[1]
    assert call_kwargs["filtros"]["fuente"] == ["todojujuy"]
    assert call_kwargs["filtros"]["fecha_desde"] == date(2025, 1, 1)


def test_filtros_none_cuando_ragfilters_vacio():
    repo = _make_repo([])
    r = Retriever(_make_embedder(), repo, top_k=5)

    r.retrieve("query")

    call_kwargs = repo.buscar_por_similitud.call_args[1]
    assert call_kwargs["filtros"] is None


def test_lista_vacia_sin_excepcion():
    repo = _make_repo([])
    r = Retriever(_make_embedder(), repo)

    result = r.retrieve("sin matches")

    assert result.docs == []


def test_metadata_completa():
    repo = _make_repo([])
    r = Retriever(_make_embedder(name="e5-base"), repo, top_k=5)

    result = r.retrieve("hola")

    assert result.query == "hola"
    assert result.embedder_model == "e5-base"
    assert result.duracion_ms >= 0


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def test_log_info_contiene_metadata_minima(caplog):
    import logging

    n = _make_mock_noticia(1)
    repo = _make_repo([(n, 0.15)])
    r = Retriever(_make_embedder(), repo, top_k=3)

    with caplog.at_level(logging.INFO, logger="femiscraper.rag.retriever"):
        r.retrieve("femicidio", filtros=RAGFilters(fuente=["todojujuy"]))

    combined = " ".join(rec.getMessage() for rec in caplog.records)
    assert "query" in combined
    assert "top_k" in combined
    assert "duracion_ms" in combined
    assert "n_docs" in combined
    assert "todojujuy" in combined


def test_log_debug_contiene_ids_y_distancias(caplog):
    import logging

    n0 = _make_mock_noticia(10)
    n1 = _make_mock_noticia(20)
    repo = _make_repo([(n0, 0.1), (n1, 0.2)])
    r = Retriever(_make_embedder(), repo, top_k=5)

    with caplog.at_level(logging.DEBUG, logger="femiscraper.rag.retriever"):
        r.retrieve("x")

    debug_msgs = " ".join(
        rec.getMessage() for rec in caplog.records if rec.levelno == logging.DEBUG
    )
    assert "10" in debug_msgs
    assert "20" in debug_msgs


def test_logs_no_exponen_embedding_ni_contenido(caplog):
    import logging

    n = _make_mock_noticia(1)
    repo = _make_repo([(n, 0.1)])
    r = Retriever(_make_embedder(), repo, top_k=5)

    with caplog.at_level(logging.DEBUG, logger="femiscraper.rag.retriever"):
        r.retrieve("x")

    all_msgs = " ".join(rec.getMessage() for rec in caplog.records)
    assert "contenido secreto" not in all_msgs
    assert str([0.1] * 768) not in all_msgs


# ---------------------------------------------------------------------------
# top_k por llamada (sin mutar el estado compartido del singleton)
# ---------------------------------------------------------------------------

def test_top_k_por_llamada_no_muta_el_default():
    repo = _make_repo([])
    r = Retriever(_make_embedder(), repo, top_k=5)

    r.retrieve("query", top_k=12)

    assert repo.buscar_por_similitud.call_args[1]["top_k"] == 12
    r.retrieve("query")
    assert repo.buscar_por_similitud.call_args[1]["top_k"] == 5


def test_top_k_por_llamada_fuera_de_rango_lanza_error():
    r = Retriever(_make_embedder(), _make_repo([]))
    with pytest.raises(ValueError, match=r"\[1.*100\]"):
        r.retrieve("query", top_k=MAX_TOP_K + 1)


def test_con_repo_comparte_embedder_y_top_k():
    embedder = _make_embedder()
    original = Retriever(embedder, _make_repo(), top_k=7)
    otro_repo = _make_repo([])

    nuevo = original.con_repo(otro_repo)

    assert nuevo is not original
    assert nuevo._embedder is embedder
    assert nuevo._repo is otro_repo
    assert nuevo._top_k == 7
