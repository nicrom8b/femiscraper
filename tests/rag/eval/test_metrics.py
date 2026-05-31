import math

import pytest

from femiscraper.rag.eval.metrics import mrr, ndcg_at_k, precision_at_k, recall_at_k


# ---------------------------------------------------------------------------
# mrr
# ---------------------------------------------------------------------------

def test_mrr_relevante_en_posicion_1():
    assert mrr([101, 102, 103], {101}) == pytest.approx(1.0)


def test_mrr_relevante_en_posicion_3():
    assert mrr([101, 102, 103], {103}) == pytest.approx(1 / 3)


def test_mrr_sin_relevantes_en_ranking():
    assert mrr([101, 102, 103], {999}) == 0.0


def test_mrr_relevantes_vacio_retorna_nan():
    result = mrr([101, 102], set())
    assert math.isnan(result)


def test_mrr_primer_relevante_gana():
    assert mrr([101, 102, 103], {102, 103}) == pytest.approx(1 / 2)


# ---------------------------------------------------------------------------
# precision_at_k
# ---------------------------------------------------------------------------

def test_precision_at_k_basico():
    assert precision_at_k([101, 102, 103, 104, 105], {101, 103}, k=5) == pytest.approx(2 / 5)


def test_precision_at_k_mayor_que_ranking():
    assert precision_at_k([101, 102], {101}, k=5) == pytest.approx(1 / 5)


def test_precision_at_k_invalido_lanza_error():
    with pytest.raises(ValueError):
        precision_at_k([101], {101}, k=0)


def test_precision_at_k_todos_relevantes():
    assert precision_at_k([101, 102, 103], {101, 102, 103}, k=3) == pytest.approx(1.0)


def test_precision_at_k_ninguno_relevante():
    assert precision_at_k([101, 102, 103], {999}, k=3) == pytest.approx(0.0)


def test_precision_at_k_relevantes_vacio_nan():
    result = precision_at_k([101, 102], set(), k=2)
    assert math.isnan(result)


# ---------------------------------------------------------------------------
# recall_at_k
# ---------------------------------------------------------------------------

def test_recall_at_k_basico():
    assert recall_at_k([101, 102, 103], {101, 102, 999}, k=3) == pytest.approx(2 / 3)


def test_recall_at_k_todos_recuperados():
    assert recall_at_k([101, 102, 103], {101, 102}, k=3) == pytest.approx(1.0)


def test_recall_at_k_relevantes_vacio_nan():
    result = recall_at_k([101], set(), k=1)
    assert math.isnan(result)


def test_recall_at_k_invalido_lanza_error():
    with pytest.raises(ValueError):
        recall_at_k([101], {101}, k=0)


def test_recall_at_k_ninguno_recuperado():
    assert recall_at_k([101, 102], {999}, k=2) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# ndcg_at_k
# ---------------------------------------------------------------------------

def test_ndcg_at_k_ranking_perfecto():
    assert ndcg_at_k([101, 102, 999], {101, 102}, k=3) == pytest.approx(1.0)


def test_ndcg_at_k_ninguno_relevante():
    assert ndcg_at_k([201, 202, 203], {101, 102}, k=3) == 0.0


def test_ndcg_at_k_relevante_en_posicion_2():
    assert ndcg_at_k([101, 102, 103], {102}, k=3) == pytest.approx(1 / math.log2(3))


def test_ndcg_at_k_relevantes_vacio_nan():
    result = ndcg_at_k([101, 102], set(), k=2)
    assert math.isnan(result)


def test_ndcg_at_k_invalido_lanza_error():
    with pytest.raises(ValueError):
        ndcg_at_k([101], {101}, k=0)
