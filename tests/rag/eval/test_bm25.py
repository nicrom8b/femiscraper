import pytest

from femiscraper.rag.eval.bm25 import BM25Index


def test_construye_sin_error():
    idx = BM25Index([(1, "femicidio en Jujuy"), (2, "choque en ruta 9")])
    assert idx.size == 2


def test_query_devuelve_relevantes_al_tope():
    idx = BM25Index([
        (1, "femicidio en Jujuy"),
        (2, "femicidio violencia de género"),
        (3, "choque en ruta 9"),
    ])
    result = idx.query("femicidio", top_k=3)
    top_ids = [r[0] for r in result]
    assert 1 in top_ids[:2]
    assert 2 in top_ids[:2]


def test_query_es_determinista():
    idx = BM25Index([
        (1, "femicidio en Jujuy"),
        (2, "violencia de género"),
        (3, "accidente vial"),
    ])
    r1 = idx.query("femicidio", top_k=5)
    r2 = idx.query("femicidio", top_k=5)
    assert r1 == r2


def test_query_vacio_lanza_error():
    idx = BM25Index([(1, "texto")])
    with pytest.raises(ValueError):
        idx.query("", top_k=3)


def test_sin_matches_no_rompe():
    idx = BM25Index([(1, "hola mundo"), (2, "otro texto")])
    result = idx.query("femicidio", top_k=5)
    assert isinstance(result, list)
